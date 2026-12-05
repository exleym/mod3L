"""Round spacer / standoff with optional hex nut trap.

Algebra-mode example. Print orientation: axis vertical, sitting on Z=0. The
bottom edge chamfer doubles as elephant's-foot compensation.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import *

from mod3l.core import screw
from mod3l.core.features import hex_pocket
from mod3l.core.registry import part


@dataclass(frozen=True)
class SpacerParams:
    outer_d: float = 8.0
    """Outer diameter (mm)."""
    height: float = 10.0
    """Height (mm)."""
    screw: str = "M3"
    """Screw size the bore clears."""
    nut_trap: bool = False
    """Hex pocket in the bottom for a captive nut."""
    chamfer: float = 0.5
    """Chamfer on top and bottom outer edges (mm). 0 disables."""

    def __post_init__(self) -> None:
        s = screw(self.screw)
        min_od = (s.nut_af * 1.155 if self.nut_trap else s.clearance_d) + 2 * 0.8
        if self.outer_d < min_od:
            raise ValueError(f"outer_d {self.outer_d} < {min_od:.2f} needed for {self.screw}")
        if self.nut_trap and self.height < s.nut_h + 1.0:
            raise ValueError("height too small for nut trap + 1mm floor")


@part(
    "spacer",
    SpacerParams,
    summary="Round spacer/standoff, optional captive-nut trap",
    tags=("hardware",),
    variants={
        "m3-nut-trap": {"outer_d": 10, "nut_trap": True},
        "m5-tall": {"screw": "M5", "outer_d": 12, "height": 30},
    },
)
def build(p: SpacerParams) -> Part:
    s = screw(p.screw)
    up = (Align.CENTER, Align.CENTER, Align.MIN)

    body = Cylinder(p.outer_d / 2, p.height, align=up)
    if p.chamfer > 0:
        rims = body.edges().filter_by(GeomType.CIRCLE)
        body = chamfer(rims, p.chamfer)

    body -= Cylinder(s.clearance_d / 2, p.height, align=up)
    if p.nut_trap:
        body -= extrude(hex_pocket(s.nut_af), amount=s.nut_h)
    return body
