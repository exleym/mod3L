"""Geometry + printability checks.

:func:`analyze` produces a :class:`PartReport` that the CLI prints, the hooks use
for fast feedback, and the generic test-suite asserts on. Errors mean "this will
not slice / not fit"; warnings mean "look at this before printing".

Convention: parts are modelled **in print orientation**, Z up, resting on Z=0.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
from build123d import Part

from mod3l.core.printing import PRINTER, Printer

#: Faces steeper than this from vertical (i.e. closer to horizontal-facing-down)
#: are counted as overhangs needing support.
OVERHANG_ANGLE_DEG = 45.0
_EPS = 1e-3


@dataclass
class PartReport:
    name: str
    valid: bool
    manifold: bool
    n_solids: int
    volume_mm3: float
    surface_area_mm2: float
    bbox_min: tuple[float, float, float]
    bbox_size: tuple[float, float, float]
    overhang_area_mm2: float
    printer: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def mass_g(self, density_g_cm3: float = 1.24, infill: float = 1.0) -> float:
        """Rough mass (PLA ≈ 1.24 g/cm³). ``infill`` is a crude solid fraction."""
        return self.volume_mm3 / 1000 * density_g_cm3 * infill

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ok"] = self.ok
        d["mass_g_solid_pla"] = round(self.mass_g(), 2)
        return d

    def summary(self) -> str:
        sx, sy, sz = self.bbox_size
        status = "OK" if self.ok else "FAIL"
        lines = [
            f"[{status}] {self.name}",
            f"  size      {sx:.2f} x {sy:.2f} x {sz:.2f} mm   (printer: {self.printer})",
            f"  volume    {self.volume_mm3:,.1f} mm³  (~{self.mass_g():.1f} g solid PLA)",
            f"  solids    {self.n_solids}   valid={self.valid}   manifold={self.manifold}",
            f"  overhang  {self.overhang_area_mm2:,.1f} mm² beyond {OVERHANG_ANGLE_DEG:.0f}°",
        ]
        lines += [f"  ERROR: {e}" for e in self.errors]
        lines += [f"  warn:  {w}" for w in self.warnings]
        return "\n".join(lines)


def overhang_area(shape: Part, angle_deg: float = OVERHANG_ANGLE_DEG, tol: float = 0.2) -> float:
    """Area (mm²) of downward-facing surface steeper than ``angle_deg`` from vertical,
    excluding faces lying on the build plate."""
    verts, tris = shape.tessellate(tol)
    if not tris:
        return 0.0
    v = np.array([(p.X, p.Y, p.Z) for p in verts])
    t = np.array(tris)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    cross = np.cross(b - a, c - a)
    area2 = np.linalg.norm(cross, axis=1)
    nz = np.divide(cross[:, 2], area2, out=np.zeros_like(area2), where=area2 > 0)
    z_floor = v[:, 2].min()
    on_bed = np.all(np.stack([a[:, 2], b[:, 2], c[:, 2]]) <= z_floor + _EPS, axis=0)
    # nz below this => overhang. +1° margin so exact-45° chamfers/teardrops (the
    # standard self-supporting angle) aren't flagged due to tessellation noise.
    limit = -math.cos(math.radians(90 - angle_deg - 1.0))
    mask = (nz < limit) & ~on_bed
    return float(area2[mask].sum() / 2)


def analyze(shape: Part, name: str = "part", printer: Printer = PRINTER) -> PartReport:
    bb = shape.bounding_box()
    size = (bb.size.X, bb.size.Y, bb.size.Z)
    solids = shape.solids()
    report = PartReport(
        name=name,
        valid=bool(shape.is_valid),
        manifold=bool(shape.is_manifold),
        n_solids=len(solids),
        volume_mm3=float(shape.volume),
        surface_area_mm2=float(shape.area),
        bbox_min=(bb.min.X, bb.min.Y, bb.min.Z),
        bbox_size=size,
        overhang_area_mm2=0.0,
        printer=printer.name,
    )

    if not report.valid:
        report.errors.append("shape is not valid (OCCT BRepCheck failed)")
    if not report.manifold:
        report.errors.append("shape is not manifold / watertight")
    if report.n_solids == 0:
        report.errors.append("no solids (did the builder return a sketch or empty part?)")
    if report.volume_mm3 <= _EPS:
        report.errors.append("zero or negative volume")

    over = [
        f"{axis}={s:.1f}>{lim:.0f}"
        for axis, s, lim in zip("XYZ", size, printer.build_volume, strict=True)
        if s > lim
    ]
    if over:
        report.errors.append(f"exceeds build volume as oriented: {', '.join(over)}")

    if report.n_solids > 1:
        report.warnings.append(
            f"{report.n_solids} separate solids; intended? (multi-body prints are fine, "
            "accidental disjoint geometry is not)"
        )
    if abs(bb.min.Z) > _EPS:
        report.warnings.append(
            f"part does not rest on Z=0 (min Z={bb.min.Z:.3f}); model in print orientation"
        )
    if min(size) < printer.min_feature:
        report.warnings.append(
            f"smallest dimension {min(size):.2f}mm < nozzle-scale feature {printer.min_feature}mm"
        )

    if report.valid and report.n_solids:
        report.overhang_area_mm2 = overhang_area(shape)
        if report.overhang_area_mm2 > 1.0:
            report.warnings.append(
                f"{report.overhang_area_mm2:.0f}mm² of overhang >{OVERHANG_ANGLE_DEG:.0f}° "
                "will need supports or a chamfer"
            )
    return report


#: Overlap below this (mm³) is numerical noise from touching faces, not interference.
INTERFERENCE_TOL_MM3 = 1e-3


@dataclass(frozen=True)
class Interference:
    a: str
    b: str
    volume_mm3: float

    def __str__(self) -> str:
        return f"{self.a} ∩ {self.b}: {self.volume_mm3:.3f} mm³"


def _boxes_overlap(a: Part, b: Part) -> bool:
    ba, bb = a.bounding_box(), b.bounding_box()
    lo_a, hi_a, lo_b, hi_b = tuple(ba.min), tuple(ba.max), tuple(bb.min), tuple(bb.max)
    return all(lo_a[i] <= hi_b[i] and lo_b[i] <= hi_a[i] for i in range(3))


def interferences(
    shapes: list[tuple[str, Part]], tol: float = INTERFERENCE_TOL_MM3
) -> list[Interference]:
    """Pairs of labelled shapes whose solids overlap by more than ``tol`` mm³.

    Bounding boxes are compared first, so only nearby pairs pay for a boolean.
    """
    found = []
    for i, (la, a) in enumerate(shapes):
        for lb, b in shapes[i + 1 :]:
            if not _boxes_overlap(a, b):
                continue
            common = a & b
            vol = common.volume if common is not None else 0.0
            if vol > tol:
                found.append(Interference(la, lb, vol))
    return found
