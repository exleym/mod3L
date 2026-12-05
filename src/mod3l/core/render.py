"""Headless multi-view PNG rendering.

Why this exists: the interactive viewer (OCP CAD Viewer) is for humans. An AI
agent iterating on geometry needs a *file* it can look at. ``render_views``
draws iso / front / right / top / back / bottom views with a tiny numpy z-buffer
rasterizer (correct occlusion, no GPU/VTK), overlays BREP edges and silhouettes
CAD-style, and labels orthographic views with real mm coordinates, so it works
in CI, in docs builds and in agent sessions.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from build123d import Align, Box, Part

from mod3l.core.export import BUILD_DIR

RENDER_DIR = BUILD_DIR / "renders"

#: name -> (elevation°, azimuth°), matplotlib convention (camera on +X at azim 0).
VIEWS: dict[str, tuple[float, float]] = {
    "iso": (28, -55),
    "front (-Y)": (0, -90),
    "right (+X)": (0, 0),
    "top (+Z)": (90, -90),
    "iso back": (28, 125),
    "bottom (-Z)": (-90, -90),
}

#: Component colours for assemblies (first is the single-part colour).
PALETTE: tuple[tuple[float, float, float], ...] = (
    (0.42, 0.62, 0.90),  # steel blue
    (0.93, 0.62, 0.30),  # amber
    (0.45, 0.75, 0.48),  # green
    (0.80, 0.45, 0.70),  # magenta
    (0.60, 0.60, 0.62),  # grey
    (0.35, 0.78, 0.80),  # teal
)
_EDGE = np.array([0.08, 0.10, 0.16])
_BG = np.array([1.0, 1.0, 1.0])


@dataclass(frozen=True)
class Camera:
    d: np.ndarray  # unit vector target -> camera
    right: np.ndarray
    up: np.ndarray

    @classmethod
    def from_angles(cls, elev: float, azim: float) -> Camera:
        e, a = math.radians(elev), math.radians(azim)
        d = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        right = np.array([-math.sin(a), math.cos(a), 0.0])
        up = np.cross(d, right)
        return cls(d, right, up / np.linalg.norm(up))

    def axis_label(self, v: np.ndarray) -> str | None:
        """'X', '-Y', ... if ``v`` is world-axis aligned, else None."""
        i = int(np.argmax(np.abs(v)))
        if abs(v[i]) < 0.999:
            return None
        return ("" if v[i] > 0 else "-") + "XYZ"[i]


def _tessellate(shape: Part, tol: float) -> np.ndarray:
    verts, tris = shape.tessellate(tol)
    v = np.array([(p.X, p.Y, p.Z) for p in verts], dtype=float)
    return v[np.array(tris)]  # (n, 3, 3)


def _edge_polylines(shape: Part, step: float) -> list[np.ndarray]:
    lines = []
    for edge in shape.edges():
        n = max(2, math.ceil(edge.length / step) + 1)
        pts = edge.positions(list(np.linspace(0.0, 1.0, n)))
        lines.append(np.array([(p.X, p.Y, p.Z) for p in pts]))
    return lines


def _rasterize(tri: np.ndarray, cam: Camera, center, span, px: int, base: np.ndarray):
    """Return (rgb image, depth buffer, mask) for one view. ``base``: (n, 3) colours."""
    rel = tri - center
    sx = (rel @ cam.right / span + 1) * 0.5 * (px - 1)
    sy = (1 - (rel @ cam.up / span + 1) * 0.5) * (px - 1)
    sz = rel @ cam.d  # larger = nearer

    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True) + 1e-12
    light = cam.d + 0.45 * cam.up + 0.35 * cam.right
    light /= np.linalg.norm(light)
    lum = 0.30 + 0.70 * np.abs(normals @ light)

    zbuf = np.full((px, px), -np.inf)
    rgb = np.zeros((px, px, 3))
    for i in range(len(tri)):
        x, y, z = sx[i], sy[i], sz[i]
        x0, x1 = max(math.floor(x.min()), 0), min(math.ceil(x.max()), px - 1)
        y0, y1 = max(math.floor(y.min()), 0), min(math.ceil(y.max()), px - 1)
        if x0 > x1 or y0 > y1:
            continue
        area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if abs(area) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        w0 = ((x[1] - gx) * (y[2] - gy) - (x[2] - gx) * (y[1] - gy)) / area
        w1 = ((x[2] - gx) * (y[0] - gy) - (x[0] - gx) * (y[2] - gy)) / area
        w2 = 1 - w0 - w1
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not inside.any():
            continue
        depth = w0 * z[0] + w1 * z[1] + w2 * z[2]
        sub = zbuf[y0 : y1 + 1, x0 : x1 + 1]
        win = inside & (depth > sub)
        sub[win] = depth[win]
        rgb[y0 : y1 + 1, x0 : x1 + 1][win] = base[i] * lum[i]

    mask = np.isfinite(zbuf)
    img = np.where(mask[..., None], np.clip(rgb + 0.06, 0, 1), _BG)
    return img, zbuf, mask


def _overlay_edges(img, zbuf, mask, lines, cam, center, span, px, tol):
    # Depth-discontinuity silhouettes (curved-surface outlines aren't BREP edges).
    z = np.where(mask, zbuf, -1e9)
    jump = span * 0.04
    sil = np.zeros_like(mask)
    sil[:, 1:] |= np.abs(np.diff(z, axis=1)) > jump
    sil[1:, :] |= np.abs(np.diff(z, axis=0)) > jump
    img[sil] = _EDGE

    # BREP edges, depth-tested against the z-buffer.
    for pts in lines:
        rel = pts - center
        xs = np.rint((rel @ cam.right / span + 1) * 0.5 * (px - 1)).astype(int)
        ys = np.rint((1 - (rel @ cam.up / span + 1) * 0.5) * (px - 1)).astype(int)
        ds = rel @ cam.d
        ok = (xs >= 0) & (xs < px) & (ys >= 0) & (ys < px)
        xs, ys, ds = xs[ok], ys[ok], ds[ok]
        visible = ds >= zbuf[ys, xs] - tol
        img[ys[visible], xs[visible]] = _EDGE


def section(shapes: Sequence[Part], axis: str = "Y") -> list[Part]:
    """Cut away the half nearest the front camera (``-axis`` side), keeping ``axis >= 0``.

    The cut faces then face the front (-Y) view, like a half-section drawing.
    Shapes entirely on the removed side are dropped.
    """
    i = "XYZ".index(axis)
    out = []
    for shape in shapes:
        bb = shape.bounding_box()
        size = 2 * max(bb.size.X, bb.size.Y, bb.size.Z) + 2 * max(map(abs, (*bb.min, *bb.max)))
        align = [Align.CENTER] * 3
        align[i] = Align.MIN
        keep = shape & Box(size, size, size, align=tuple(align))
        if keep is not None and keep.volume > 1e-9:
            out.append(keep)
    return out


def render_views(
    shape: Part | Sequence[Part],
    path: Path,
    title: str = "",
    views: dict[str, tuple[float, float]] | None = None,
    tol: float = 0.05,
    size_px: int = 1500,
    colors: Sequence[tuple[float, float, float]] | None = None,
) -> Path:
    """Render ``shape`` (or several, e.g. an assembly) to a grid PNG at ``path``.

    ``colors`` gives one RGB colour per shape; by default they cycle :data:`PALETTE`.
    """
    views = views or VIEWS
    shapes = [shape] if isinstance(shape, Part) else list(shape)
    colors = list(colors) if colors else [PALETTE[i % len(PALETTE)] for i in range(len(shapes))]
    tris = [_tessellate(s, tol) for s in shapes]
    base = np.concatenate([np.tile(c, (len(t), 1)) for c, t in zip(colors, tris, strict=True)])
    tri = np.concatenate(tris)
    flat = tri.reshape(-1, 3)
    lo, hi = flat.min(0), flat.max(0)
    center = (lo + hi) / 2
    span = float(np.linalg.norm(hi - lo)) / 2 * 1.04  # bounding sphere: same scale every view

    ncols = 3 if len(views) > 4 else 2
    nrows = math.ceil(len(views) / ncols)
    px = int(size_px / ncols)
    lines = [ln for s in shapes for ln in _edge_polylines(s, step=2 * span / px)]

    dpi = 100
    fig, axes = plt.subplots(
        nrows, ncols, figsize=(size_px / dpi, size_px / dpi * nrows / ncols * 1.08), dpi=dpi
    )
    for ax, (name, (elev, azim)) in zip(np.ravel(axes), views.items(), strict=False):
        cam = Camera.from_angles(elev, azim)
        img, zbuf, mask = _rasterize(tri, cam, center, span, px, base)
        _overlay_edges(img, zbuf, mask, lines, cam, center, span, px, tol=span * 0.01)

        cr, cu = center @ cam.right, center @ cam.up
        ax.imshow(img, extent=(cr - span, cr + span, cu - span, cu + span), interpolation="lanczos")
        rl, ul = cam.axis_label(cam.right), cam.axis_label(cam.up)
        if rl and ul:  # orthographic, axis-aligned: real mm coordinates
            ax.set_xlabel(f"{rl} (mm)", fontsize=8)
            ax.set_ylabel(f"{ul} (mm)", fontsize=8)
            ax.tick_params(labelsize=7)
            ax.grid(alpha=0.25, linewidth=0.5)
        else:
            ax.set_xticks([])
            ax.set_yticks([])
        ax.set_title(name, fontsize=10)
    for ax in np.ravel(axes)[len(views) :]:
        ax.axis("off")

    sx, sy, sz = hi - lo
    fig.suptitle(f"{title}   [{sx:.1f} × {sy:.1f} × {sz:.1f} mm]", fontsize=12)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path
