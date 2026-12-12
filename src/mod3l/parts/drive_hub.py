"""Drive hub: a round flange carrying the male drive-interface boss, plus a gear mounted on it.

The hub is the fixed half of the standard drive joint (``mod3l.core.interfaces``): a pilot
and radial-flank lugs, with a heat-set insert in each lug. A gear (or anything else with
the matching socket) drops over the boss, seats on the hub's shoulder, and is clamped by
countersunk screws from its far face. Use it to print-test the joint, or as a template for
putting the boss on a real part (motor adapter, output shaft, bearing race).

Print orientation: flange on the bed, boss up. The insert holes are vertical and open
upward, so inserts go in with the iron from above.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Align, Cylinder, GeomType, Part, Pos, Rot, chamfer

from mod3l.core.assembly import Component, assembly
from mod3l.core.gears import SpurGear
from mod3l.core.interfaces import SIZES, DriveInterface
from mod3l.core.printing import Fit, heat_set_insert, hole_d
from mod3l.core.registry import part

SHOULDER = 4.0
"""Radial width of the flange face the driven part clamps against (mm)."""


@dataclass(frozen=True)
class DriveHubParams:
    size: str = "medium"
    """Interface size: "small" (3 lugs), "medium" (4) or "large" (6)."""
    thread: str = "M3"
    """Screw thread; each lug takes the project's heat-set insert for it."""
    bore: float = 5.0
    """Shaft diameter through the hub (mm), 0 for none."""
    bore_fit: str = "snug"
    """Fit class of the bore on its shaft."""

    def __post_init__(self) -> None:
        iface = self.interface  # validates size and thread
        Fit(self.bore_fit)
        r_b = iface.spec.bolt_circle_d / 2
        ins = heat_set_insert(self.thread)
        limit = r_b - ins.hole_d / 2 - ins.wall
        if self.bore < 0 or hole_d(self.bore, self.bore_fit) / 2 > limit:
            raise ValueError(f"bore {self.bore} must be within 0–{2 * limit:.1f} for {self.size}")

    @property
    def interface(self) -> DriveInterface:
        return DriveInterface(self.size, self.thread)

    @property
    def flange_d(self) -> float:
        return self.interface.spec.lug_d + 2 * SHOULDER

    @property
    def flange_t(self) -> float:
        """Insert hole depth below the boss plus the insert's floor wall, up to a whole mm."""
        ins = heat_set_insert(self.thread)
        need = ins.depth - self.interface.boss_h + ins.wall
        return float(math.ceil(need))


@part(
    "drive-hub",
    DriveHubParams,
    summary="Hub with the male drive-interface boss and insert holes",
    tags=("interface", "hub"),
    variants={"small": {"size": "small"}, "large": {"size": "large"}},
)
def drive_hub(p: DriveHubParams) -> Part:
    iface, t = p.interface, p.flange_t
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    body = Cylinder(p.flange_d / 2, t, align=up)
    body = chamfer(body.edges().filter_by(GeomType.CIRCLE).sort_by()[0], 0.5)  # elephant's foot
    body += Pos(0, 0, t) * iface.boss()
    body -= Pos(0, 0, t) * iface.insert_holes()
    if p.bore > 0:
        body -= Cylinder(hole_d(p.bore, p.bore_fit) / 2, 3 * (t + iface.boss_h))
    return body


@dataclass(frozen=True)
class GearOnHubParams:
    size: str = "medium"
    """Interface size shared by the hub and the gear's socket."""

    def __post_init__(self) -> None:
        if self.size not in SIZES:
            raise ValueError(f"size must be one of {sorted(SIZES)}, got {self.size!r}")

    def gear(self) -> SpurGear:
        return SpurGear(n_teeth=32, face_width=10, interface=self.size)


@assembly(
    "gear-on-hub",
    GearOnHubParams,
    summary="Spur gear seated on a drive hub through the drive interface",
    tags=("interface", "gear"),
    variants={"small": {"size": "small"}, "large": {"size": "large"}},
)
def gear_on_hub(p: GearOnHubParams) -> list[Component]:
    hub = DriveHubParams(size=p.size)
    gear = p.gear()
    # The gear prints socket-up; flip it so the socket faces down onto the boss and its
    # face seats on the hub's shoulder. Lugs are symmetric about X, so they stay aligned.
    seat = Pos(0, 0, hub.flange_t + gear.face_width) * Rot(180, 0, 0)
    return [
        Component("drive-hub", hub, label="hub"),
        Component("spur-gear", gear, seat, label="gear"),
    ]
