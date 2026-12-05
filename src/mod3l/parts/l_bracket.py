"""L-bracket with screw holes, inner fillet and optional edge gussets.

Builder-mode example. Print orientation: horizontal leg flat on the bed, vertical
leg standing up along +Z, so the vertical-leg holes are horizontal → teardrops.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import *

from mod3l.core import part, screw
from mod3l.core.features import teardrop


@dataclass(frozen=True)
class LBracketParams:
    width: float = 20.0
    """Bracket width along Y (mm)."""
    leg_x: float = 40.0
    """Horizontal (bed) leg length along X, including thickness (mm)."""
    leg_z: float = 30.0
    """Vertical leg height along Z, including thickness (mm)."""
    thickness: float = 4.0
    """Wall thickness of both legs (mm)."""
    fillet_r: float = 3.0
    """Inner-corner fillet radius (mm). 0 disables."""
    screw: str = "M3"
    """Screw size key from ``mod3l.core.printing.SCREWS``."""
    gussets: bool = True
    """Add triangular gussets along both Y edges."""
    gusset_t: float = 2.4
    """Gusset thickness along Y (mm)."""

    def __post_init__(self) -> None:
        s = screw(self.screw)  # raises on unknown size
        if self.thickness < 1.2:
            raise ValueError("thickness must be >= 1.2mm (3 perimeters @ 0.4)")
        side_walls = 2 * self.gusset_t if self.gussets else 0
        if self.width - side_walls < s.head_d + 1.0:
            raise ValueError(f"width {self.width} too narrow for {self.screw} head + gussets")
        for leg in (self.leg_x, self.leg_z):
            if leg - self.thickness - self.fillet_r < s.head_d:
                raise ValueError(f"leg too short for {self.screw} head beyond the fillet")


@part(
    "l-bracket",
    LBracketParams,
    summary="Parametric L-bracket with teardrop holes and gussets",
    tags=("bracket", "hardware"),
    variants={
        "m4-heavy": {"screw": "M4", "width": 25, "thickness": 6, "leg_x": 50, "leg_z": 40},
        "no-gussets": {"gussets": False, "fillet_r": 0},
    },
)
def build(p: LBracketParams) -> Part:
    s = screw(p.screw)
    t = p.thickness
    with BuildPart() as bracket:
        # L profile drawn in XZ (sketch-local x→X, y→Z), extruded symmetric in Y.
        with BuildSketch(Plane.XZ) as profile:
            with BuildLine():
                Polyline(
                    (0, 0), (p.leg_x, 0), (p.leg_x, t), (t, t), (t, p.leg_z), (0, p.leg_z),
                    close=True,
                )  # fmt: skip
            make_face()
            if p.fillet_r > 0:
                fillet(profile.vertices().sort_by_distance(Vector(t, t, 0))[0], p.fillet_r)
        extrude(amount=p.width / 2, both=True)

        if p.gussets:
            g = min(p.leg_x, p.leg_z) * 0.6
            for y in (-(p.width - p.gusset_t) / 2, (p.width - p.gusset_t) / 2):
                with BuildSketch(Plane.XZ.offset(-y)):
                    Polygon((t, t), (t + g, t), (t, t + g), align=None)
                extrude(amount=p.gusset_t / 2, both=True)

        # Bed-leg hole: vertical, centred in the free length beyond the fillet.
        x_hole = (t + p.fillet_r + p.leg_x) / 2
        with Locations(Pos(x_hole, 0, t)):
            Hole(s.clearance_d / 2, depth=t)

        # Vertical-leg hole: horizontal axis (X) → teardrop pointing +Z.
        z_hole = (t + p.fillet_r + p.leg_z) / 2
        with BuildSketch(Plane.YZ), Locations((0, z_hole)):
            insert(teardrop(s.clearance_d / 2))
        extrude(amount=t, mode=Mode.SUBTRACT)

    return bracket.part
