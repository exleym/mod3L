"""Crossed-roller bearing family: fit-test raceway segment and printed roller.

A crossed-roller bearing runs cylindrical rollers (length ≈ diameter) in one square
channel between the rings, each roller's axis at 45° to the bearing axis and alternate
rollers crossed at 90°. One row of rollers carries radial, axial and tilting loads.

Cross-section (radius → right, Z up) at the pitch radius ``R``::

        inner ring   │gap│   outer ring
                     │   │
                ╱╲   │   │
               ╱  ╲      ← square channel, side = roller_d + 2·clearance,
               ╲  ╱        rotated 45° (a "diamond") and centred on (R, z_c)
                ╲╱

The full bearing splits the inner ring at the channel's inner corner for assembly. That
comes later; this module has the pieces for the first test print:

* ``cross-roller``: the printed roller (Ø8 × 7.6 mm), standing on one end with
  chamfered ends. Steel 8 × 8 dowel pins are a later upgrade (``full`` variant).
* ``cross-roller-arc``: a **fit-test segment** of the raceway, one solid. The rings are
  fused below the channel (separate arcs would fall apart radially), the running gap is
  open above it like in the real bearing, and the channel is open at both ends so
  rollers slide in. The channel clearance is engraved on top in 0.01 mm (``20`` = 0.20).
* ``cross-roller-arc-kit`` (assembly): the arc loaded with crossed rollers at the full
  bearing's roller pitch, to check that neighbouring rollers clear each other.

Print orientation: the arc lies flat on its bottom; the upper channel faces are 45°
overhangs and the channel's top corner opens into the gap, so no supports. The roller
stands upright (axis Z): round in XY, and the bottom chamfer absorbs elephant's foot.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import *

from mod3l.core import part
from mod3l.core.assembly import Component, assembly
from mod3l.core.features import clearance_label
from mod3l.core.printing import PRINTER, Fit, fit

#: Engraved label font size: bold at 5.5 mm keeps strokes >= 0.6 mm (see tolerance gauge).
LABEL_H = 5.5
#: Labels are engraved two layers deep.
ENGRAVE_DEPTH = 2 * PRINTER.layer_height


@dataclass(frozen=True)
class Raceway:
    """Channel geometry shared by every part of the bearing (all mm)."""

    pitch_d: float
    """Diameter of the circle through the roller centres."""
    roller_d: float
    """Roller diameter. Roller length must not exceed it (the channel is square)."""
    clearance: float
    """Per-side clearance between roller and channel faces."""
    land: float
    """Solid material above and below the channel."""

    @property
    def r(self) -> float:
        """Pitch radius."""
        return self.pitch_d / 2

    @property
    def side(self) -> float:
        """Side of the square channel."""
        return self.roller_d + 2 * self.clearance

    @property
    def h(self) -> float:
        """Half-diagonal of the channel: its corners are ``h`` from the centre."""
        return self.side / math.sqrt(2)

    @property
    def z_c(self) -> float:
        """Height of the channel centre above the bottom face."""
        return self.land + self.h

    @property
    def height(self) -> float:
        """Overall ring height."""
        return 2 * self.z_c

    @property
    def gap(self) -> float:
        """Radial running gap between the rings (total).

        Rings can shift radially by ``±√2·clearance`` before the channel faces stop them;
        each side keeps a sliding fit beyond that so they never rub.
        """
        return 2 * (math.sqrt(2) * self.clearance + fit(Fit.SLIDING))

    def channel(self) -> Sketch:
        """The diamond, in section coordinates (x = radius, y = Z)."""
        r, h, z = self.r, self.h, self.z_c
        return Polygon((r - h, z), (r, z + h), (r + h, z), (r, z - h), align=None)


@dataclass(frozen=True)
class CrossRollerParams:
    d: float = 8.0
    """Roller diameter (mm). Match the raceway's ``roller_d``."""
    length: float = 7.6
    """Roller length (mm), at most ``d``. Shorter than ``d`` on purpose: each end faces
    the concave outer-race cone, which curves toward the end's rim (~0.11 mm at pitch
    Ø70), so a full-length roller would rub on its ends before its sides."""
    chamfer: float = 0.5
    """Chamfer on both end edges: keeps them off the channel corners (mm)."""

    def __post_init__(self) -> None:
        if self.d < 2 * PRINTER.min_wall:
            raise ValueError(f"d {self.d} < {2 * PRINTER.min_wall} mm")
        if not 0 < self.length <= self.d:
            raise ValueError(f"length must be in (0, d={self.d}], got {self.length}")
        if self.chamfer < 0 or 2 * self.chamfer >= min(self.d / 2, self.length):
            raise ValueError(
                f"chamfer {self.chamfer} too large for a {self.d}x{self.length} roller"
            )


@part(
    "cross-roller",
    CrossRollerParams,
    summary="Printed roller for the crossed-roller bearing",
    tags=("bearing",),
    variants={"full": {"length": 8.0}},  # 8x8, the size of the steel-pin upgrade
)
def build_roller(p: CrossRollerParams) -> Part:
    body = Cylinder(p.d / 2, p.length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if p.chamfer > 0:
        body = chamfer(body.edges().filter_by(GeomType.CIRCLE), p.chamfer)
    return body


@dataclass(frozen=True)
class CrossRollerArcParams:
    pitch_d: float = 70.0
    """Pitch diameter of the bearing this segment tests (mm)."""
    roller_d: float = 8.0
    """Roller diameter (mm)."""
    clearance: float = fit(Fit.SLIDING)
    """Per-side clearance between roller and channel faces (mm). Engraved on top."""
    land: float = 2.0
    """Material above and below the channel (mm)."""
    wall: float = 3.0
    """Radial material behind each channel corner, inner and outer ring (mm)."""
    angle: float = 75.0
    """Arc length of the segment (degrees). 75° holds 5 rollers at the 24-roller pitch."""
    labels: bool = True
    """Engrave the clearance (in 0.01 mm) on the outer ring's top face."""

    def __post_init__(self) -> None:
        if self.clearance < 0:
            raise ValueError(f"clearance must be >= 0, got {self.clearance}")
        if min(self.land, self.wall) < PRINTER.min_wall:
            raise ValueError(f"land and wall must be >= printer min_wall {PRINTER.min_wall}")
        if not 0 < self.angle < 180:
            raise ValueError(f"angle must be in (0, 180) degrees, got {self.angle}")
        if self.r_inner <= 0:
            raise ValueError("pitch_d too small for the roller and wall")
        if self.labels and self.land < ENGRAVE_DEPTH + PRINTER.min_wall:
            raise ValueError(f"land {self.land} too thin to engrave the label")

    @property
    def raceway(self) -> Raceway:
        return Raceway(self.pitch_d, self.roller_d, self.clearance, self.land)

    @property
    def r_inner(self) -> float:
        """Inner radius of the segment (mm)."""
        rw = self.raceway
        return rw.r - rw.h - self.wall

    @property
    def r_outer(self) -> float:
        """Outer radius of the segment (mm)."""
        rw = self.raceway
        return rw.r + rw.h + self.wall


def _revolve_section(section: Sketch, angle: float) -> Part:
    """Revolve a section (x = radius, y = Z) about Z by ``angle``, centred on +X."""
    return Rot(0, 0, -angle / 2) * revolve(Plane.XZ * section, Axis.Z, revolution_arc=angle)


@part(
    "cross-roller-arc",
    CrossRollerArcParams,
    summary="Raceway segment for test-fitting crossed rollers (one solid, open ends)",
    tags=("bearing", "calibration"),
    variants={"tight": {"clearance": 0.15}, "open": {"clearance": 0.25}},
)
def build_arc(p: CrossRollerArcParams) -> Part:
    rw = p.raceway
    width = p.r_outer - p.r_inner
    section = Pos(p.r_inner, 0) * Rectangle(width, rw.height, align=(Align.MIN, Align.MIN))
    section -= rw.channel()
    # Running gap from the channel's top corner up through the top face.
    section -= Pos(rw.r, rw.z_c) * Rectangle(rw.gap, rw.height, align=(Align.CENTER, Align.MIN))
    arc = _revolve_section(section, p.angle)

    if p.labels:
        r_label = (rw.r + rw.gap / 2 + p.r_outer) / 2
        text = Text(clearance_label(p.clearance), font_size=LABEL_H, font_style=FontStyle.BOLD)
        # Reads from outside the arc: baseline tangential, letter tops pointing outward.
        top = Plane.XY.offset(rw.height)
        arc -= extrude(top * Pos(r_label, 0) * Rot(0, 0, -90) * text, amount=-ENGRAVE_DEPTH)
    return arc


@dataclass(frozen=True)
class CrossRollerArcKitParams:
    clearance: float = fit(Fit.SLIDING)
    """Channel clearance of the arc (mm)."""
    roller_count: int = 24
    """Rollers in the full bearing: sets the spacing (360°/count) tested here. Even."""

    def __post_init__(self) -> None:
        if self.roller_count < 4 or self.roller_count % 2:
            raise ValueError(f"roller_count must be an even integer >= 4, got {self.roller_count}")


def roller_location(rw: Raceway, length: float, azimuth: float, crossed: bool) -> Location:
    """Move an upright roller (resting on Z=0) to the channel at ``azimuth`` degrees.

    The roller axis tilts 45° in the radial plane, outward-up, or outward-down if
    ``crossed``, so it is normal to one pair of channel faces and rolls on the other.
    """
    tilt = -45 if crossed else 45
    return Rot(0, 0, azimuth) * Pos(rw.r, 0, rw.z_c) * Rot(0, tilt, 0) * Pos(0, 0, -length / 2)


@assembly(
    "cross-roller-arc-kit",
    CrossRollerArcKitParams,
    summary="Fit-test arc loaded with crossed rollers at the bearing's roller pitch",
    tags=("bearing", "calibration"),
    variants={"tight": {"clearance": 0.15}, "open": {"clearance": 0.25}},
)
def arc_kit(p: CrossRollerArcKitParams) -> list[Component]:
    arc = CrossRollerArcParams(clearance=p.clearance)
    roller = CrossRollerParams(d=arc.roller_d)
    pitch = 360 / p.roller_count
    n = int(arc.angle // pitch)
    comps = [Component("cross-roller-arc", arc, label="arc")]
    for i in range(n):
        azimuth = (i - (n - 1) / 2) * pitch
        loc = roller_location(arc.raceway, roller.length, azimuth, crossed=bool(i % 2))
        comps.append(Component("cross-roller", roller, loc, label=f"roller-{i}"))
    return comps
