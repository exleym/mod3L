"""Involute gears from ``mod3l.core.gears``, registered as printable parts, plus a meshed pair.

The gear classes are their own params, so ``-p n_teeth=40`` works on the CLI the same as
``SpurGear(n_teeth=40)`` in code. To use a gear inside another part, import the class from
``mod3l.core.gears`` and call ``.build()``.

Print orientation: flat on a face, axis vertical, so the tooth profile is drawn in each
layer at full XY resolution. Helical flanks lean by the helix angle, which stays under the
45° overhang limit; herringbones print with no support.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import Part

from mod3l.core.assembly import Component, assembly
from mod3l.core.gears import Gear, HelicalGear, HerringboneGear, SpurGear, mesh_location
from mod3l.core.registry import part

TAGS = ("gear", "power-transmission")

# Variants are deliberately few: each one is built, checked, rendered and exported by the
# generic suite, and helical sweeps are slow. The gear-pair variants cover both hands.


@part(
    "spur-gear",
    SpurGear,
    summary="Involute spur gear",
    tags=TAGS,
    variants={
        "shifted-z10": {"n_teeth": 10, "profile_shift": 0.3, "bore": 3.0},
    },
)
def spur_gear(g: SpurGear) -> Part:
    """Involute spur gear."""
    return g.build()


@part(
    "helical-gear",
    HelicalGear,
    summary="Involute helical gear (mesh with the opposite hand)",
    tags=TAGS,
)
def helical_gear(g: HelicalGear) -> Part:
    """Involute helical gear."""
    return g.build()


@part(
    "herringbone-gear",
    HerringboneGear,
    summary="Involute herringbone (double-helical) gear",
    tags=TAGS,
)
def herringbone_gear(g: HerringboneGear) -> Part:
    """Involute herringbone gear."""
    return g.build()


_KINDS: dict[str, tuple[str, type[Gear]]] = {
    "spur": ("spur-gear", SpurGear),
    "helical": ("helical-gear", HelicalGear),
    "herringbone": ("herringbone-gear", HerringboneGear),
}


@dataclass(frozen=True)
class GearPairParams:
    kind: str = "spur"
    """Gear type: "spur", "helical" or "herringbone"."""
    module: float = 1.5
    """Normal module (mm), shared by both gears."""
    pinion_teeth: int = 12
    """Teeth on the small gear (at the origin)."""
    gear_teeth: int = 24
    """Teeth on the large gear (on +X)."""
    helix_angle: float = 20.0
    """Helix angle (°) for helical and herringbone pairs; ignored for spur."""
    face_width: float = 8.0
    """Face width of both gears (mm)."""
    bore: float = 5.0
    """Shaft diameter of both gears (mm)."""
    turn: float = 0.0
    """Rotation of the pinion (°); the gear follows at the tooth ratio."""

    def __post_init__(self) -> None:
        if self.kind not in _KINDS:
            raise ValueError(f"kind must be one of {sorted(_KINDS)}, got {self.kind!r}")
        self.gears()  # validates both gears

    def gears(self) -> tuple[Gear, Gear]:
        cls = _KINDS[self.kind][1]
        common = {"module": self.module, "face_width": self.face_width, "bore": self.bore}
        if issubclass(cls, HelicalGear):
            common["helix_angle"] = self.helix_angle
            return (
                cls(n_teeth=self.pinion_teeth, hand="right", **common),
                cls(n_teeth=self.gear_teeth, hand="left", **common),
            )
        return cls(n_teeth=self.pinion_teeth, **common), cls(n_teeth=self.gear_teeth, **common)


@assembly(
    "gear-pair",
    GearPairParams,
    summary="Pinion and gear meshed at their centre distance (checks backlash clears)",
    tags=TAGS,
    variants={
        "herringbone": {"kind": "herringbone", "helix_angle": 30.0},
    },
)
def gear_pair(p: GearPairParams) -> list[Component]:
    from build123d import Rot

    name = _KINDS[p.kind][0]
    pinion, gear = p.gears()
    return [
        Component(name, pinion, Rot(0, 0, p.turn), label="pinion"),
        Component(name, gear, mesh_location(pinion, gear, turn=p.turn), label="gear"),
    ]
