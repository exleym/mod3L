"""Tolerance gauge: measure real printed fits to calibrate ``core/printing.CLEARANCE``.

Two parts, printed together on one plate:

* ``tolerance-gauge``: a plate with a row of vertical holes. Hole *i* has diameter
  ``nominal_d + 2 * (start + i * step)``, so its **per-side** clearance grows by ``step``.
  Each hole is engraved with that clearance in hundredths of a mm (``15`` = 0.15 mm/side),
  which is the unit of ``CLEARANCE``.
* ``tolerance-gauge-pin``: a single pin at exactly ``nominal_d`` on a grip tab.
* ``tolerance-gauge-kit`` (assembly): the pin seated in one of the holes, for viewing.

Use: push the pin into each hole and note the label where the fit is press / snug /
sliding / loose; those labels are the per-side ``CLEARANCE[Fit.*]`` values for this
printer and filament. Trying a steel reference of the nominal diameter instead (drill-bit
shank, dowel) calibrates holes against hardware.

Print orientation: both parts flat on the bed with hole/pin axes vertical (Z), which is
the orientation of most holes in other parts, so the numbers transfer. Hole edges are
chamfered: the bottom chamfer absorbs elephant's foot, the top one is a lead-in.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import *

from mod3l.core import part
from mod3l.core.assembly import Component, assembly
from mod3l.core.printing import PRINTER

#: Shared default so a plate and pin built with defaults always match.
NOMINAL_D = 5.0
#: Label font size: bold at 5.5 mm gives ~0.64 mm strokes (FDM text rule: >= 0.6 mm).
LABEL_H = 5.5
#: Gap between the largest hole and the labels, and between neighbouring labels (mm).
LABEL_GAP = 1.0
#: Plate / tab corner radius (cosmetic).
CORNER_R = 2.0
#: Labels are engraved two layers deep so they read clearly on the top surface.
ENGRAVE_DEPTH = 2 * PRINTER.layer_height


@dataclass(frozen=True)
class ToleranceGaugeParams:
    nominal_d: float = NOMINAL_D
    """Nominal pin diameter the holes are sized around (mm)."""
    start: float = 0.0
    """Per-side clearance of the first hole (mm). Negative means interference."""
    step: float = 0.05
    """Per-side clearance increment from one hole to the next (mm)."""
    count: int = 8
    """Number of holes."""
    thickness: float = 4.0
    """Plate thickness, i.e. hole engagement length (mm)."""
    web: float = 3.0
    """Minimum material between neighbouring holes and to the plate edges (mm)."""
    chamfer: float = 0.4
    """Chamfer on both hole edges: elephant's-foot relief and lead-in (mm). 0 disables."""
    labels: bool = True
    """Engrave each hole's per-side clearance (in 0.01 mm) next to it."""

    def __post_init__(self) -> None:
        if not isinstance(self.count, int) or self.count < 2:
            raise ValueError(f"count must be an integer >= 2, got {self.count!r}")
        if self.step <= 0:
            raise ValueError(f"step must be > 0 (mm per side), got {self.step}")
        if self.nominal_d <= 0:
            raise ValueError(f"nominal_d must be > 0, got {self.nominal_d}")
        if min(self.hole_diameters) < PRINTER.min_wall:
            raise ValueError(
                f"smallest hole {min(self.hole_diameters):.2f} mm is below "
                f"{PRINTER.min_wall} mm; raise start or nominal_d"
            )
        if self.web < PRINTER.min_wall:
            raise ValueError(f"web {self.web} < printer min_wall {PRINTER.min_wall}")
        if self.chamfer < 0 or 2 * self.chamfer >= min(self.thickness, self.web):
            raise ValueError(f"chamfer {self.chamfer} must be >= 0 and < half of thickness and web")
        if self.labels and self.thickness < ENGRAVE_DEPTH + PRINTER.min_wall:
            raise ValueError(f"thickness {self.thickness} too thin to engrave labels")

    @property
    def clearances(self) -> tuple[float, ...]:
        """Per-side clearance of each hole, first to last (mm)."""
        return tuple(self.start + i * self.step for i in range(self.count))

    @property
    def hole_diameters(self) -> tuple[float, ...]:
        """Modelled diameter of each hole (mm)."""
        return tuple(self.nominal_d + 2 * c for c in self.clearances)

    @property
    def labels_text(self) -> tuple[str, ...]:
        """Engraved label of each hole: per-side clearance in hundredths of a mm."""
        return tuple(clearance_label(c) for c in self.clearances)

    @property
    def min_pitch(self) -> float:
        """Hole spacing the holes alone need (largest neighbours keep ``web``). Labels can
        widen the actual spacing: see :func:`pitch`."""
        return max(self.hole_diameters) + self.web


def clearance_label(clearance: float) -> str:
    """Per-side clearance (mm) → engraved label in hundredths of a mm: 0.15 → "15"."""
    return f"{round(clearance * 100, 2) + 0.0:g}"  # + 0.0 turns -0.0 into 0.0


def _label(text: str) -> Sketch:
    return Text(text, font_size=LABEL_H, font_style=FontStyle.BOLD)


def pitch(p: ToleranceGaugeParams) -> float:
    """Actual hole spacing along X: ``min_pitch``, widened so the labels don't touch."""
    if not p.labels:
        return p.min_pitch
    widest = max(_label(t).bounding_box().size.X for t in p.labels_text)
    return max(p.min_pitch, widest + LABEL_GAP)


def hole_positions(p: ToleranceGaugeParams) -> list[float]:
    """X of each hole centre, smallest clearance first; the row is centred on X=0, Y=0."""
    step_x = pitch(p)
    return [(i - (p.count - 1) / 2) * step_x for i in range(p.count)]


def _chamfered_hole(d: float, depth: float, c: float) -> Part:
    """Through-hole cutter from Z=0 to ``depth`` with 45° chamfers of ``c`` at both ends."""
    r = d / 2
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    cutter = Cylinder(r, depth, align=up)
    if c > 0:
        cutter += Cone(r + c, r, c, align=up)  # bottom: elephant's-foot relief
        cutter += Pos(0, 0, depth - c) * Cone(r, r + c, c, align=up)  # top: lead-in
    return cutter


@part(
    "tolerance-gauge",
    ToleranceGaugeParams,
    summary="Hole plate stepping per-side clearance, to calibrate printed fits",
    tags=("calibration",),
    variants={
        "fine": {"step": 0.025, "count": 10},
        "m3": {"nominal_d": 3.0},
    },
)
def build(p: ToleranceGaugeParams) -> Part:
    max_d = max(p.hole_diameters)
    label_band = LABEL_GAP + LABEL_H if p.labels else 0.0
    step_x = pitch(p)
    length = p.count * step_x + p.web
    y_max = max_d / 2 + p.web  # holes on the X axis, labels toward -Y
    y_min = -(max_d / 2 + label_band + p.web)

    plate = Pos(0, (y_max + y_min) / 2) * extrude(
        RectangleRounded(length, y_max - y_min, CORNER_R), amount=p.thickness
    )

    xs = hole_positions(p)
    for x, d in zip(xs, p.hole_diameters, strict=True):
        plate -= Pos(x, 0) * _chamfered_hole(d, p.thickness, p.chamfer)

    if p.labels:
        label_y = -(max_d / 2 + LABEL_GAP + LABEL_H / 2)
        top = Plane.XY.offset(p.thickness)
        for x, text in zip(xs, p.labels_text, strict=True):
            plate -= extrude(top * Pos(x, label_y) * _label(text), amount=-ENGRAVE_DEPTH)
    return plate


@dataclass(frozen=True)
class ToleranceGaugePinParams:
    nominal_d: float = NOMINAL_D
    """Pin diameter (mm). Match the gauge plate's ``nominal_d``."""
    length: float = 10.0
    """Pin height above the grip tab (mm). Keep it longer than the plate thickness."""
    tab_t: float = 2.0
    """Grip tab thickness (mm)."""
    chamfer: float = 0.4
    """Lead-in chamfer on the pin tip (mm). 0 disables."""
    root_fillet: float = 1.0
    """Fillet where the pin meets the tab, for strength (mm). 0 disables."""

    def __post_init__(self) -> None:
        if self.nominal_d < 2 * PRINTER.min_wall:
            raise ValueError(f"nominal_d {self.nominal_d} < {2 * PRINTER.min_wall} mm")
        if self.tab_t < 2 * PRINTER.layer_height:
            raise ValueError(f"tab_t {self.tab_t} too thin")
        if self.chamfer < 0 or self.chamfer >= self.nominal_d / 4:
            raise ValueError(f"chamfer {self.chamfer} must be in [0, nominal_d/4)")
        if self.root_fillet < 0 or self.chamfer + self.root_fillet >= self.length:
            raise ValueError("root_fillet must be >= 0 and leave room for the pin")

    @property
    def tab_size(self) -> tuple[float, float]:
        """Grip tab footprint (X, Y): a margin around the pin to hold on to (mm)."""
        return (self.nominal_d + 16.0, self.nominal_d + 8.0)


@part(
    "tolerance-gauge-pin",
    ToleranceGaugePinParams,
    summary="Reference pin at nominal diameter for the tolerance gauge",
    tags=("calibration",),
    variants={"m3": {"nominal_d": 3.0}},
)
def build_pin(p: ToleranceGaugePinParams) -> Part:
    r = p.nominal_d / 2
    tab = extrude(RectangleRounded(*p.tab_size, CORNER_R), amount=p.tab_t)
    pin = Pos(0, 0, p.tab_t) * Cylinder(r, p.length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = tab + pin

    def pin_rim(z: float) -> Edge:
        rims = body.edges().filter_by(GeomType.CIRCLE).filter_by(lambda e: abs(e.radius - r) < 1e-6)
        return rims.sort_by_distance(Vector(r, 0, z))[0]

    if p.chamfer > 0:
        body = chamfer(pin_rim(p.tab_t + p.length), p.chamfer)
    if p.root_fillet > 0:
        body = fillet(pin_rim(p.tab_t), p.root_fillet)
    return body


@dataclass(frozen=True)
class ToleranceGaugeKitParams:
    hole: int = 4
    """Hole the pin is seated in, 0 = smallest clearance (default 4 = 0.20 mm/side)."""
    nominal_d: float = NOMINAL_D
    """Nominal diameter shared by plate and pin (mm)."""

    def __post_init__(self) -> None:
        count = ToleranceGaugeParams(nominal_d=self.nominal_d).count
        if not 0 <= self.hole < count:
            raise ValueError(f"hole must be in [0, {count}), got {self.hole}")


@assembly(
    "tolerance-gauge-kit",
    ToleranceGaugeKitParams,
    summary="Gauge plate with the reference pin seated in one hole",
    tags=("calibration",),
    variants={"press": {"hole": 1}, "m3": {"nominal_d": 3.0}},
)
def kit(p: ToleranceGaugeKitParams) -> list[Component]:
    plate = ToleranceGaugeParams(nominal_d=p.nominal_d)
    pin = ToleranceGaugePinParams(nominal_d=p.nominal_d)
    # Plate rides on the straight part of the pin: above the root fillet, below the tip chamfer.
    straight = pin.length - pin.root_fillet - pin.chamfer
    z = pin.tab_t + pin.root_fillet + (straight - plate.thickness) / 2
    x = hole_positions(plate)[p.hole]
    return [
        Component("tolerance-gauge", plate, Pos(0, 0, z), label="plate"),
        Component("tolerance-gauge-pin", pin, Pos(x, 0, 0), label="pin"),
    ]
