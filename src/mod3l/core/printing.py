"""Printer profile and FDM design rules.

Calibrate these once against *your* printer + filament (print a tolerance test,
measure, update) and every part in the repo inherits the numbers. Parts should
never hard-code clearances; they should ask for ``fit(...)`` or ``PRINTER.*``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class Printer:
    name: str
    #: Usable build volume in mm (X, Y, Z).
    build_volume: tuple[float, float, float]
    nozzle: float = 0.4
    layer_height: float = 0.2

    @property
    def min_wall(self) -> float:
        """Thinnest wall that slices to at least two perimeters."""
        return 2 * self.nozzle

    @property
    def min_feature(self) -> float:
        """Smallest XY feature worth modelling."""
        return self.nozzle


#: The default printer: Prusa MK4 (250 × 210 × 220 mm, stock 0.4 mm nozzle).
PRINTER = Printer(name="prusa-mk4", build_volume=(250.0, 210.0, 220.0))


class Fit(StrEnum):
    """Named clearance classes (per side, i.e. radial for holes/pins)."""

    PRESS = "press"  # interference-ish; needs force, won't come apart
    SNUG = "snug"  # tight by hand, holds position
    SLIDING = "sliding"  # moves freely with little slop
    LOOSE = "loose"  # drops in; for hinges / rotating joints


#: Per-side clearance in mm for each fit: the smallest clearance giving that fit on a
#: printed ``tolerance-gauge`` (5 mm printed pin, vertical holes).
#: Calibrated 2026-12-05: Prusa MK4 (0.4 nozzle), Overture PETG 240/85 °C, PR #3. Readings:
#: 0.05 press (won't come out) · 0.10 holds, pulls out by hand · 0.15 static ·
#: 0.20 tight slide · 0.25 open slide · 0.30+ sloppy.
CLEARANCE: dict[Fit, float] = {
    Fit.PRESS: 0.05,
    Fit.SNUG: 0.10,
    Fit.SLIDING: 0.20,
    Fit.LOOSE: 0.30,
}


def fit(fit_class: Fit | str) -> float:
    """Per-side clearance (mm) for a fit class."""
    return CLEARANCE[Fit(fit_class)]


def hole_d(nominal_d: float, fit_class: Fit | str = Fit.SLIDING) -> float:
    """Diameter to model a hole that accepts a pin/shaft of ``nominal_d``."""
    return nominal_d + 2 * fit(fit_class)


def pin_d(nominal_d: float, fit_class: Fit | str = Fit.SLIDING) -> float:
    """Diameter to model a pin that goes into a hole of ``nominal_d``."""
    return nominal_d - 2 * fit(fit_class)


# Common metric hardware (mm). Clearance holes are "normal" fit for FDM.
@dataclass(frozen=True)
class Screw:
    size: str
    d: float  # nominal major diameter
    clearance_d: float  # through-hole
    tap_d: float  # hole to self-tap/thread into plastic
    head_d: float  # socket head cap screw head diameter
    head_h: float
    nut_af: float  # hex nut across-flats
    nut_h: float
    csk_head_d: float  # countersunk (ISO 10642, 90°) head diameter


SCREWS: dict[str, Screw] = {
    "M2": Screw("M2", 2.0, 2.4, 1.7, 3.8, 2.0, 4.0, 1.6, 4.4),
    "M2.5": Screw("M2.5", 2.5, 2.9, 2.1, 4.5, 2.5, 5.0, 2.0, 5.5),
    "M3": Screw("M3", 3.0, 3.4, 2.6, 5.5, 3.0, 5.5, 2.4, 6.72),
    "M4": Screw("M4", 4.0, 4.5, 3.5, 7.0, 4.0, 7.0, 3.2, 8.96),
    "M5": Screw("M5", 5.0, 5.5, 4.4, 8.5, 5.0, 8.0, 4.0, 11.2),
}


def screw(size: str) -> Screw:
    try:
        return SCREWS[size]
    except KeyError:
        raise KeyError(f"Unknown screw {size!r}; known: {', '.join(SCREWS)}") from None


@dataclass(frozen=True)
class HeatSetInsert:
    """The heat-set insert the project uses for one thread size, and the hole modelled for it."""

    thread: str  # screw size it takes (key into ``SCREWS``)
    hole_d: float  # modelled hole diameter
    depth: float  # blind hole depth: insert length plus room for displaced plastic
    wall: float  # minimum plastic around the hole (sides and floor); the insert spreads it


#: The one place insert geometry lives: every part asks for ``heat_set_insert(thread)``.
#: Switching insert brand or length for the project means editing a row here.
#: M3: 4.0 mm hole × 6.5 mm blind depth, 2 mm minimum wall (the user's stock insert;
#: starting values given 2026-12-12, not yet print-verified).
INSERTS: dict[str, HeatSetInsert] = {
    "M3": HeatSetInsert("M3", hole_d=4.0, depth=6.5, wall=2.0),
}


def heat_set_insert(thread: str) -> HeatSetInsert:
    """The project's heat-set insert for a thread size (e.g. "M3")."""
    try:
        return INSERTS[thread]
    except KeyError:
        raise KeyError(
            f"No heat-set insert defined for {thread!r}; known: {', '.join(INSERTS)}"
        ) from None
