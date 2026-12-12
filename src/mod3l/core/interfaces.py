"""Drive interface: a standard torque joint between a driven part (gear, pulley, arm) and a hub.

One profile defines both halves: a round **pilot** that centres the joint, plus ``N``
**lugs** with radial flanks that carry the torque. Because the flanks are radial, the
contact force is purely tangential: no wedging and no hoop stress trying to split the
socket open (the way a square drive's corners do). Countersunk screws from the driven
part's face clamp it into heat-set inserts in the hub's lugs, so the part that wears out
(the gear) has no inserts in it and is cheap to reprint.

::

    driven part (e.g. gear)             hub
    ┌──────────────┐  ← pocket (top)    ┌──┐  boss: the profile minus fit
    │   ┌─┐  ┌─┐   │                 ┌──┘  └──┐   insert in each lug
    │   │ │  │ │   │  countersinks   │  hub   │
    └───▽─┘──▽─┘───┘  ← (bed face)   └────────┘

Sizes keep the same shape and scale the lug count and diameters: S = 3 lugs, M = 4,
L = 6, all on one screw size. Mating parts must agree on size, so the dimensions are a fixed
table of round numbers. ``thread`` picks the screws, and the project's heat-set insert
for that thread comes from ``printing.INSERTS``;
validation checks it fits in the lugs.

Frame: the interface axis is +Z, lug 0 is centred on +X, and the lugs are symmetric
about X, so flipping a part over (``Rot(180, 0, 0)``) keeps the lugs aligned.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import (
    Align,
    Circle,
    Cone,
    Cylinder,
    Face,
    Line,
    Part,
    Pos,
    Rot,
    Sketch,
    ThreePointArc,
    Wire,
    extrude,
    fillet,
    offset,
)

from mod3l.core.printing import PRINTER, Fit, Screw, fit, heat_set_insert, hole_d, screw

#: Fillet on every lug corner (mm). Lug roots are the stress raisers, and the nozzle can't
#: print a sharp inside corner anyway.
LUG_FILLET = 1.0

_UP = (Align.CENTER, Align.CENTER, Align.MIN)  # sits on Z=0


@dataclass(frozen=True)
class _Size:
    lugs: int
    pilot_d: float
    bolt_circle_d: float
    lug_d: float
    depth: float  # pocket depth = lug engagement


SIZES: dict[str, _Size] = {
    "small": _Size(lugs=3, pilot_d=8.0, bolt_circle_d=18.0, lug_d=26.0, depth=3.0),
    "medium": _Size(lugs=4, pilot_d=12.0, bolt_circle_d=22.0, lug_d=30.0, depth=4.0),
    "large": _Size(lugs=6, pilot_d=20.0, bolt_circle_d=32.0, lug_d=40.0, depth=5.0),
}


@dataclass(frozen=True)
class DriveInterface:
    """One size of the drive interface with its hardware."""

    size: str = "medium"
    """Interface size: "small" (3 lugs), "medium" (4) or "large" (6)."""
    thread: str = "M3"
    """Screw thread; the hub takes the project's heat-set insert for it (``printing.INSERTS``)."""

    def __post_init__(self) -> None:
        if self.size not in SIZES:
            raise ValueError(f"interface size must be one of {sorted(SIZES)}, got {self.size!r}")
        ins = heat_set_insert(self.thread)  # KeyError if none is defined
        s, wall = self.spec, ins.wall
        r_b = s.bolt_circle_d / 2
        around = min(r_b * math.sin(math.pi / (2 * s.lugs)), s.lug_d / 2 - r_b)
        if around - ins.hole_d / 2 < wall:
            raise ValueError(
                f"{self.size} interface: the {ins.thread} insert (Ø{ins.hole_d}) leaves "
                f"{around - ins.hole_d / 2:.2f} mm of lug around it (insert wants ≥ {wall:.2f})"
            )

    @property
    def spec(self) -> _Size:
        return SIZES[self.size]

    @property
    def screw(self) -> Screw:
        return screw(self.thread)

    @property
    def lug_r(self) -> float:
        """Outer radius of the lugs on the boss (the socket is ``fit(SNUG)`` larger)."""
        return self.spec.lug_d / 2

    @property
    def socket_r(self) -> float:
        """Outer radius of the socket pocket."""
        return self.lug_r + fit(Fit.SNUG)

    @property
    def boss_h(self) -> float:
        """Boss height: short of the pocket depth so the faces clamp, not the boss end."""
        return self.spec.depth - fit(Fit.SLIDING)

    @property
    def countersink_r(self) -> float:
        return hole_d(self.screw.csk_head_d, Fit.SNUG) / 2

    def min_floor(self) -> float:
        """Thinnest floor under the pocket that still holds a countersunk head."""
        return self.countersink_r - self.screw.clearance_d / 2 + 2 * PRINTER.min_wall

    def bolt_angles(self) -> list[float]:
        """Lug (and screw) centre angles in degrees, lug 0 on +X."""
        return [360 * k / self.spec.lugs for k in range(self.spec.lugs)]

    def profile(self) -> Sketch:
        """The boss outline on XY: pilot circle plus filleted radial-flank lugs."""
        s, r = self.spec, self.lug_r
        half = math.pi / (2 * s.lugs)  # each lug spans π/N: half lug, half gap
        shape = Circle(s.pilot_d / 2)
        for a in self.bolt_angles():
            p0 = (r * math.cos(-half), r * math.sin(-half))
            p1 = (r * math.cos(half), r * math.sin(half))
            wedge = Face(Wire([Line((0, 0), p0), ThreePointArc(p0, (r, 0), p1), Line(p1, (0, 0))]))
            shape += Rot(0, 0, a) * wedge
        return fillet(shape.vertices(), LUG_FILLET)

    def socket(self, thickness: float) -> Part:
        """Cutter for a driven part of ``thickness`` on Z=0: pocket in the top face,
        clearance holes through it, countersinks in the bed face."""
        d = self.spec.depth
        if thickness - d < self.min_floor():
            raise ValueError(
                f"{self.size} interface needs ≥ {d + self.min_floor():.2f} mm of thickness "
                f"(pocket {d} + floor for the countersinks), got {thickness}"
            )
        cut = Pos(0, 0, thickness - d) * extrude(offset(self.profile(), fit(Fit.SNUG)), d + 1)
        r_b, r_c, r_k = self.spec.bolt_circle_d / 2, self.screw.clearance_d / 2, self.countersink_r
        for a in self.bolt_angles():
            at = Rot(0, 0, a) * Pos(r_b, 0, 0)
            cut += at * Pos(0, 0, -1) * Cylinder(r_c, thickness + 2, align=_UP)
            # 90° countersink, extended 1 mm below the face so no surface coincides.
            cut += at * Pos(0, 0, -1) * Cone(r_k + 1, r_c, r_k - r_c + 1, align=_UP)
        return cut

    def boss(self) -> Part:
        """The male half, standing on Z=0 (add it to the hub's mating face)."""
        return extrude(self.profile(), self.boss_h)

    def insert_holes(self) -> Part:
        """Cutter for the insert holes, opening at the boss top (Z = ``boss_h``)."""
        ins, r_b = heat_set_insert(self.thread), self.spec.bolt_circle_d / 2
        top = self.boss_h
        cut = Part()
        for a in self.bolt_angles():
            cut += (
                Rot(0, 0, a)
                * Pos(r_b, 0, top - ins.depth)
                * Cylinder(ins.hole_d / 2, ins.depth + 1, align=_UP)
            )
        return cut
