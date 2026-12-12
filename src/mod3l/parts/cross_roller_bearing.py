"""Crossed-roller bearing family: flanged bearing, printed roller and raceway fit test.

A crossed-roller bearing runs cylindrical rollers (length ≈ diameter) in one square
channel between the rings, each roller's axis at 45° to the bearing axis and alternate
rollers crossed at 90°. One row of rollers carries radial, axial and tilting loads.

**Size comes from the roller count.** With the roller fixed, the pitch circle is the
smallest one that fits ``roller_count`` crossed rollers with a gap between neighbours
(:func:`pitch_d`). Everything a mating part sees (bore, OD, height, insert circles) is a
round-number parameter, validated against that raceway.

Assembled cross-section (radius → right, Z up; one side of the axis)::

    outer flange ──┬─────────────────────────────┐  top face: outer race, M3 inserts
                   └──────────────┐  gap   ┌─────┤
                ┌─────────────┐   │╲      ╱│     │
                │ inner top   │  ╱  ╲    ╱ │outer│
                ├ glue + step ┤ ◇    ◇  ◇  │race │  ◇ = square channel at 45°
                │ inner bottom│  ╲  ╱    ╲ │     │
                │             │   ╲╱  gap ├─────┘
    inner flange ┴─────────────┴────────────┴─────┐  bottom face: inner race, M3 inserts
                 └────────────────────────────────┘

Parts (all built from one :class:`CrossRollerBearingParams`):

* ``cross-roller-outer``: outer race plus top flange spanning bore to OD. Printed
  flange-down.
* ``cross-roller-inner-bottom``: lower inner race half plus bottom flange spanning bore
  to OD. Printed flange-down.
* ``cross-roller-inner-top``: upper inner race half. Printed upside down (outer face on
  the bed). Its recess takes the bottom half's centring lip; the halves are **glued**.
  The joint sits at the channel's inner corner, where a small groove catches squeeze-out.
* ``cross-roller``: printed roller, Ø8 × 7.6, standing on one end.
* ``cross-roller-bearing`` (assembly): all of the above, assembled.

**Plain version** (``cross-roller-plain-outer`` / ``-plain-inner-bottom`` /
``-plain-inner-top``, assembly ``cross-roller-bearing-plain``): the same raceway, glue
joint and rollers with no flanges or holes, like a commercial bearing. Both races are the
same width with flush faces, and the bore and OD carry a large 45° chamfer as a lead-in for
a shaft or housing. Default Ø25.6 (1" snug) × Ø60 × 16. All three print flat; the inner
top half prints upside down.

Each flange sits one running gap clear of the other race, so the faces are pure mounting
plates (and dust shields), each fixed to one race.

Assembly order (no screws, no shims): set the outer race flange-down; drop in the inner top
half (it passes the outer race's lands and rests on the flange); load rollers into the open
V, alternating ±45°; press the inner bottom half in flange-up. Flipped over, the inner race
rides on the rollers and the flange gaps open.

Preload: **dry-fit first.** The halves seat on their flat joint face, which fixes the
channel at the designed clearance (axial play ``±2√2·clearance``). If it's still loose,
sand the inner top half's joint face flat on paper over glass: every 0.1 mm removed takes
0.1 mm off the axial play (the recess allows up to ``SAND_ALLOWANCE``). Stop when it turns
smoothly with no axial knock, then glue the lip (gel CA or slow epoxy, bore side only).

Fit test first:

* ``cross-roller-arc``: a raceway segment, one solid (rings fused below the channel, gap
  open above, channel open at the ends so rollers slide in), at the curvature of the
  chosen roller count. The clearance is engraved on top (``20`` = 0.20 mm/side).
* ``cross-roller-arc-kit`` (assembly): the arc loaded with crossed rollers.

Print orientation: every part prints without supports; the channel faces are 45°.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass

from build123d import *

from mod3l.core import part
from mod3l.core.assembly import Component, assembly
from mod3l.core.features import clearance_label
from mod3l.core.printing import PRINTER, Fit, fit, heat_set_insert, hole_d, screw

#: Engraved label font size: bold at 5.5 mm keeps strokes >= 0.6 mm (see tolerance gauge).
LABEL_H = 5.5
#: Labels are engraved two layers deep.
ENGRAVE_DEPTH = 2 * PRINTER.layer_height
#: Default total circumferential play of the roller set (mm, as modelled): pushed together,
#: the rollers leave this much room in all. Printed bearings measure ~1.3 mm less than the
#: model (first print: 5.3 modelled, ~4 measured, sloppy), so 3.0 should measure ~2.
ROLLER_SLACK = 3.0
#: Default channel clearance per face: a snug fit. Rollers drop into the open inner V
#: during assembly, so they never slide through a closed channel; only the arc test does.
#: Axial and radial play are each ±2√2·clearance (±0.28 mm here).
CHANNEL_CLEARANCE = fit(Fit.SNUG)
#: Glue joint: centring lip width (three perimeters) and height (five layers).
LIP_W = 3 * PRINTER.nozzle
LIP_H = 5 * PRINTER.layer_height
#: Extra recess depth over the lip, so the top half's joint face can be sanded down this
#: far to add preload: every 0.1 mm sanded off removes 0.1 mm of axial play.
SAND_ALLOWANCE = 0.5
#: Glue joint: half-diagonal of the squeeze-out groove at the channel's inner corner.
GLUE_TRAP = 1.5 * PRINTER.nozzle
#: Chamfer on the outside face edges: elephant's foot relief and lead-in for mating parts.
EDGE_CHAMFER = 0.5


# --- raceway ----------------------------------------------------------------------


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
    """Solid material above and below the channel (fit-test arc)."""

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
        """Height of the channel centre above the bottom face (fit-test arc)."""
        return self.land + self.h

    @property
    def height(self) -> float:
        """Ring height of the fit-test arc."""
        return 2 * self.z_c

    @property
    def gap(self) -> float:
        """Running gap between the rings (mm): race to race, and flange to the other race.

        Each roller set can close its whole ``2·clearance`` along its 45° face normal, so
        one ring shifts up to ``±2√2·clearance`` axially or radially against the other
        before the rollers stop it. The gap keeps a loose fit beyond that, for elastic
        deflection under load. Radially it is split evenly about the pitch circle.
        """
        return self.max_shift + fit(Fit.LOOSE)

    @property
    def max_shift(self) -> float:
        """How far one ring can move axially (or radially) from centred: ``2√2·clearance``."""
        return 2 * math.sqrt(2) * self.clearance

    def channel(self, z_c: float | None = None) -> Sketch:
        """The diamond, in section coordinates (x = radius, y = Z)."""
        r, h = self.r, self.h
        z = self.z_c if z_c is None else z_c
        return Polygon((r - h, z), (r, z + h), (r + h, z), (r, z - h), align=None)


# --- roller -----------------------------------------------------------------------


@dataclass(frozen=True)
class CrossRollerParams:
    d: float = 8.0
    """Roller diameter (mm). Match the raceway's ``roller_d``."""
    length: float = 7.6
    """Roller length (mm), at most ``d``. Shorter than ``d`` on purpose: each end faces
    the concave outer-race cone, which curves toward the end's rim (~0.1 mm at pitch
    Ø44–70), so a full-length roller would rub on its ends before its sides."""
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


def roller_location(
    rw: Raceway, length: float, azimuth: float, crossed: bool, z_c: float | None = None
) -> Location:
    """Move an upright roller (resting on Z=0) to the channel at ``azimuth`` degrees.

    The roller axis tilts 45° in the radial plane, outward-up, or outward-down if
    ``crossed``, so it is normal to one pair of channel faces and rolls on the other.
    """
    z = rw.z_c if z_c is None else z_c
    tilt = -45 if crossed else 45
    return Rot(0, 0, azimuth) * Pos(rw.r, 0, z) * Rot(0, tilt, 0) * Pos(0, 0, -length / 2)


@functools.cache
def pitch_d(
    roller_count: int, roller_d: float, roller_length: float, slack: float = ROLLER_SLACK
) -> float:
    """Pitch diameter at which ``roller_count`` crossed rollers have ``slack`` mm of total
    circumferential play (``slack / roller_count`` between each pair of neighbours).

    Neighbours crowd first at their inner ends, so this is found by bisection on the real
    roller solids rather than from the circumference.
    """
    if roller_count < 4 or roller_count % 2:
        raise ValueError(f"roller_count must be an even integer >= 4, got {roller_count}")
    if slack <= 0:
        raise ValueError(f"slack must be > 0, got {slack}")
    roller = build_roller(CrossRollerParams(d=roller_d, length=roller_length))
    step = 360 / roller_count

    def neighbour_gap(pd: float) -> float:
        rw = Raceway(pd, roller_d, 0.0, 0.0)
        a = roller_location(rw, roller_length, 0, crossed=False) * roller
        b = roller_location(rw, roller_length, step, crossed=True) * roller
        return a.distance_to(b)

    lo, hi = roller_count * roller_d / math.pi / 2, 2 * roller_count * roller_d / math.pi
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if neighbour_gap(mid) >= slack / roller_count else (mid, hi)
    return hi


# --- fit-test arc -----------------------------------------------------------------


@dataclass(frozen=True)
class CrossRollerArcParams:
    roller_count: int = 16
    """Rollers in the bearing this segment tests: sets its curvature (pitch). Even."""
    roller_d: float = 8.0
    """Roller diameter (mm)."""
    roller_length: float = 7.6
    """Roller length (mm); with ``roller_d``, sets the pitch for ``roller_count``."""
    roller_slack: float = ROLLER_SLACK
    """Total circumferential play of the full roller set (mm); sets the pitch."""
    clearance: float = CHANNEL_CLEARANCE
    """Per-side clearance between roller and channel faces (mm). Engraved on top."""
    land: float = 2.0
    """Material above and below the channel (mm)."""
    wall: float = 3.0
    """Radial material behind each channel corner, inner and outer ring (mm)."""
    pitches: int = 4
    """Segment length in roller pitches (one roller each)."""
    labels: bool = True
    """Engrave the clearance (in 0.01 mm) on the outer ring's top face."""

    def __post_init__(self) -> None:
        if self.clearance < 0:
            raise ValueError(f"clearance must be >= 0, got {self.clearance}")
        if min(self.land, self.wall) < PRINTER.min_wall:
            raise ValueError(f"land and wall must be >= printer min_wall {PRINTER.min_wall}")
        if self.pitches < 1 or not 0 < self.angle < 180:
            raise ValueError(f"segment must be 1+ pitches and < 180°, got {self.angle:.1f}°")
        if self.r_inner <= 0:
            raise ValueError("roller_count too small for the roller and wall")
        if self.labels and self.land < ENGRAVE_DEPTH + PRINTER.min_wall:
            raise ValueError(f"land {self.land} too thin to engrave the label")

    @property
    def pitch_d(self) -> float:
        return pitch_d(self.roller_count, self.roller_d, self.roller_length, self.roller_slack)

    @property
    def angle(self) -> float:
        """Arc length of the segment (degrees)."""
        return self.pitches * 360 / self.roller_count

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


def _revolve(section: Sketch, angle: float = 360) -> Part:
    """Revolve a section (x = radius, y = Z) about Z by ``angle``, centred on +X."""
    solid = revolve(Plane.XZ * section, Axis.Z, revolution_arc=angle)
    return solid if angle == 360 else Rot(0, 0, -angle / 2) * solid


@part(
    "cross-roller-arc",
    CrossRollerArcParams,
    summary="Raceway segment for test-fitting crossed rollers (one solid, open ends)",
    tags=("bearing", "calibration"),
    variants={"tight": {"clearance": 0.05}, "open": {"clearance": 0.15}},
)
def build_arc(p: CrossRollerArcParams) -> Part:
    rw = p.raceway
    width = p.r_outer - p.r_inner
    section = Pos(p.r_inner, 0) * Rectangle(width, rw.height, align=(Align.MIN, Align.MIN))
    section -= rw.channel()
    # Running gap from the channel's top corner up through the top face.
    section -= Pos(rw.r, rw.z_c) * Rectangle(rw.gap, rw.height, align=(Align.CENTER, Align.MIN))
    arc = _revolve(section, p.angle)

    if p.labels:
        r_label = (rw.r + rw.gap / 2 + p.r_outer) / 2
        text = Text(clearance_label(p.clearance), font_size=LABEL_H, font_style=FontStyle.BOLD)
        # Reads from outside the arc: baseline tangential, letter tops pointing outward.
        top = Plane.XY.offset(rw.height)
        arc -= extrude(top * Pos(r_label, 0) * Rot(0, 0, -90) * text, amount=-ENGRAVE_DEPTH)
    return arc


@dataclass(frozen=True)
class CrossRollerArcKitParams:
    clearance: float = CHANNEL_CLEARANCE
    """Channel clearance of the arc (mm)."""
    roller_count: int = 16
    """Rollers in the full bearing: sets the curvature and roller spacing. Even."""

    def __post_init__(self) -> None:
        if self.roller_count < 4 or self.roller_count % 2:
            raise ValueError(f"roller_count must be an even integer >= 4, got {self.roller_count}")


@assembly(
    "cross-roller-arc-kit",
    CrossRollerArcKitParams,
    summary="Fit-test arc loaded with crossed rollers at the bearing's roller pitch",
    tags=("bearing", "calibration"),
    variants={"tight": {"clearance": 0.05}, "open": {"clearance": 0.15}},
)
def arc_kit(p: CrossRollerArcKitParams) -> list[Component]:
    arc = CrossRollerArcParams(clearance=p.clearance, roller_count=p.roller_count)
    roller = CrossRollerParams(d=arc.roller_d, length=arc.roller_length)
    step = 360 / p.roller_count
    comps = [Component("cross-roller-arc", arc, label="arc")]
    for i in range(arc.pitches):
        azimuth = (i - (arc.pitches - 1) / 2) * step
        loc = roller_location(arc.raceway, roller.length, azimuth, crossed=bool(i % 2))
        comps.append(Component("cross-roller", roller, loc, label=f"roller-{i}"))
    return comps


# --- flanged bearing --------------------------------------------------------------


@dataclass(frozen=True)
class RacewayBearingParams:
    """Fields and checks shared by the flanged and plain bearings."""

    roller_count: int = 16
    """Number of rollers (even). Sets the pitch circle, so the size of the raceway."""
    roller_d: float = 8.0
    """Roller diameter (mm)."""
    roller_length: float = 7.6
    """Roller length (mm). Match the printed ``cross-roller``."""
    roller_slack: float = ROLLER_SLACK
    """Total circumferential play of the roller set (mm), pushed together; sets the pitch."""
    clearance: float = CHANNEL_CLEARANCE
    """Per-face clearance between roller and channel (mm). Axial and radial play are each
    ``±2√2·clearance``; sand the inner top half's joint face to reduce it further."""
    bore: float = 25.4
    """Shaft or tube diameter the bore fits (mm). Default: 1 inch tube."""
    bore_fit: str = "snug"
    """Fit class of the bore on that shaft (``press``/``snug``/``sliding``/``loose``)."""
    od: float = 65.0
    """Outside diameter (mm)."""
    height: float = 22.0
    """Overall height (mm)."""

    def __post_init__(self) -> None:
        mw = PRINTER.min_wall
        if self.roller_count < 4 or self.roller_count % 2:
            raise ValueError(f"roller_count must be an even integer >= 4, got {self.roller_count}")
        if not 0 < self.roller_length <= self.roller_d:
            raise ValueError(f"roller_length must be in (0, roller_d], got {self.roller_length}")
        if self.clearance < 0:
            raise ValueError(f"clearance must be >= 0, got {self.clearance}")
        Fit(self.bore_fit)  # raises ValueError on an unknown fit class
        rw = self.raceway
        need = LIP_W + fit(Fit.SNUG) + GLUE_TRAP + mw
        if self.inner_wall < need:
            raise ValueError(
                f"bore {self.bore_d:.2f} too large for {self.roller_count} rollers: inner race "
                f"wall {self.inner_wall:.2f} < {need:.2f} mm (max bore "
                f"{2 * (rw.r - rw.h - need):.1f})"
            )
        if self.outer_wall < 3 * mw:
            raise ValueError(
                f"od {self.od} too small for {self.roller_count} rollers: outer race wall "
                f"{self.outer_wall:.2f} < {3 * mw:.2f} mm (min od {2 * (rw.r + rw.h + 3 * mw):.1f})"
            )
        if self.land < mw:
            raise ValueError(f"height {self.height} too small: race land {self.land:.2f} < {mw} mm")

    @property
    def land(self) -> float:
        """Race material between the channel's top/bottom corner and the race face (mm)."""
        return self.z_c - self.raceway.h

    @property
    def raceway(self) -> Raceway:
        pd = pitch_d(self.roller_count, self.roller_d, self.roller_length, self.roller_slack)
        h = Raceway(0, self.roller_d, self.clearance, 0).h
        return Raceway(pd, self.roller_d, self.clearance, self.z_c - h)

    @property
    def gap(self) -> float:
        """Running gap: race to race (radially, split about the pitch circle) and flange to
        the other race (axially) (mm)."""
        return Raceway(0, self.roller_d, self.clearance, 0).gap

    @property
    def z_c(self) -> float:
        """Channel centre height: mid-height of the bearing."""
        return self.height / 2

    @property
    def bore_d(self) -> float:
        """Modelled bore diameter (mm)."""
        return hole_d(self.bore, self.bore_fit)

    @property
    def inner_wall(self) -> float:
        """Inner race material behind the channel's inner corner (mm)."""
        rw = self.raceway
        return rw.r - rw.h - self.bore_d / 2

    @property
    def outer_wall(self) -> float:
        """Outer race material behind the channel's outer corner (mm)."""
        rw = self.raceway
        return self.od / 2 - rw.r - rw.h

    @property
    def inner_top_z(self) -> float:
        """Top of the inner race (assembled, mm)."""
        return self.height


@dataclass(frozen=True)
class CrossRollerBearingParams(RacewayBearingParams):
    od: float = 65.0
    """Outside diameter of both flanges and the outer race (mm)."""
    height: float = 28.0
    """Overall height, flange face to flange face (mm)."""
    flange_t: float = 3.0
    """Flange thickness (mm). The inner race's flange is thickened to hold its inserts
    whole (see ``inner_flange_t``)."""
    screw: str = "M3"
    """Thread of the mounting screws; holes take the project's heat-set insert for it."""
    inner_holes: int = 4
    """Inserts in the bottom face (inner race). 0 disables."""
    inner_hole_circle: float = 36.0
    """Diameter of the inner insert circle (mm)."""
    outer_holes: int = 8
    """Inserts in the top face (outer race). 0 disables."""
    outer_hole_circle: float = 56.0
    """Diameter of the outer insert circle (mm)."""

    def __post_init__(self) -> None:
        mw = PRINTER.min_wall
        screw(self.screw)  # raises KeyError on an unknown size
        if self.flange_t < 2 * mw:
            raise ValueError(f"flange_t {self.flange_t} < {2 * mw} mm")
        super().__post_init__()
        for holes, circle, outer in (
            (self.inner_holes, self.inner_hole_circle, False),
            (self.outer_holes, self.outer_hole_circle, True),
        ):
            if holes:
                problem = self._insert_problem(holes, circle / 2, outer)
                if problem:
                    side = "outer" if outer else "inner"
                    raise ValueError(f"{side} inserts on Ø{circle}: {problem}")

    def _insert_problem(self, holes: int, r_c: float, outer: bool) -> str | None:
        """Why an insert circle doesn't fit in solid material, or ``None`` if it does."""
        if holes < 0:
            return "hole count must be >= 0"
        ins = heat_set_insert(self.screw)
        rr, depth, mw = ins.hole_d / 2, ins.depth, ins.wall
        rw, zc = self.raceway, self.z_c
        if holes > 1 and 2 * r_c * math.sin(math.pi / holes) < 2 * rr + mw:
            return f"{holes} holes too close together"
        if outer:  # into the top face, over the outer race
            lo, hi = rw.r + self.gap / 2 + mw + rr, self.od / 2 - mw - rr
            r_in = r_c - rr  # closest point to the channel's upper outer face
            face = zc + (rw.r + rw.h - r_in) if r_in < rw.r + rw.h else -math.inf
            cover = (self.height - depth) - face
            where = "race"
        else:  # into the bottom face: wholly inside the thickened inner flange
            lo, hi = self.bore_d / 2 + mw + rr, self.od / 2 - mw - rr
            cover = math.inf
            where = "flange"
        if not lo <= r_c <= hi:
            return f"circle must be Ø{2 * lo:.1f}–Ø{2 * hi:.1f} to stay in the {where}"
        if cover < math.sqrt(2) * mw:
            return f"insert would come within {cover / math.sqrt(2):.2f} mm of the channel"
        return None

    @property
    def land(self) -> float:
        """Race material between the channel's top/bottom corner and the flange gap (mm)."""
        h = Raceway(0, self.roller_d, self.clearance, 0).h
        return self.z_c - h - self.inner_flange_t - self.gap

    @property
    def inner_flange_t(self) -> float:
        """Inner (bottom) flange thickness: holds the inserts and their floor wall (mm)."""
        if not self.inner_holes:
            return self.flange_t
        ins = heat_set_insert(self.screw)
        return max(self.flange_t, ins.depth + ins.wall)

    @property
    def z_c(self) -> float:
        """Channel centre height: midway between the two flanges' inner faces."""
        return (self.inner_flange_t + self.height - self.flange_t) / 2

    @property
    def outer_flange_id(self) -> float:
        """Inner diameter of the outer race's flange: clears the bore by the running gap."""
        return self.bore_d + 2 * self.gap

    @property
    def inner_top_z(self) -> float:
        """Top of the inner race, one gap under the outer flange (assembled, mm)."""
        return self.height - self.flange_t - self.gap


@dataclass(frozen=True)
class CrossRollerPlainParams(RacewayBearingParams):
    od: float = 60.0
    """Outside diameter of the outer race (mm): a housing bore."""
    height: float = 16.0
    """Width of both races, face to face (mm)."""
    chamfer: float = 2.0
    """45° chamfer on the bore and outside edges, as a lead-in for a shaft or housing (mm)."""

    def __post_init__(self) -> None:
        super().__post_init__()
        mw, rw = PRINTER.min_wall, self.raceway
        if self.chamfer < 0:
            raise ValueError(f"chamfer must be >= 0, got {self.chamfer}")
        # Each chamfer runs parallel to the nearest 45° channel face; keep a structural wall.
        for name, wall in (("inner", self.inner_wall), ("outer", self.outer_wall)):
            left = (wall + rw.h + self.land - self.chamfer) / math.sqrt(2)
            face = wall + rw.h - self.gap / 2  # width of that race's end face
            if left < 3 * mw or self.chamfer > face - mw:
                raise ValueError(f"chamfer {self.chamfer} too large for the {name} race")


BEARING_VARIANTS = {
    # Friction series: same rollers and clearance, fewer rollers = smaller bearing.
    "r24": {
        "roller_count": 24,
        "bore": 45.0,
        "od": 85.0,
        "inner_hole_circle": 54.0,
        "outer_hole_circle": 76.0,
    },
    "r20": {
        "roller_count": 20,
        "bore": 35.0,
        "od": 75.0,
        "inner_hole_circle": 44.0,
        "outer_hole_circle": 66.0,
    },
    "r14": {
        "roller_count": 14,
        "bore": 20.0,
        "od": 60.0,
        "inner_hole_circle": 30.0,
        "outer_hole_circle": 51.0,
    },
    "r12": {
        "roller_count": 12,
        "bore": 15.0,
        "od": 55.0,
        "inner_hole_circle": 24.0,
        "outer_hole_circle": 46.0,
    },
}


PLAIN_VARIANTS = {
    # Friction series, as BEARING_VARIANTS; OD is the next 5 mm above the minimum.
    "r24": {"roller_count": 24, "bore": 45.0, "od": 80.0},
    "r20": {"roller_count": 20, "bore": 35.0, "od": 70.0},
    "r14": {"roller_count": 14, "bore": 20.0, "od": 55.0},
    "r12": {"roller_count": 12, "bore": 15.0, "od": 50.0},
}


def _chamfered_rect(
    r0: float, r1: float, z0: float, z1: float, corners: str = "", c: float = EDGE_CHAMFER
) -> Sketch:
    """Section rectangle (x = radius, y = Z) with a ``c`` chamfer on the named corners:
    any of ``il ol oh ih`` (inner/outer radius × low/high Z), space separated."""
    cut = set(corners.split()) if c > 0 else set()
    pts: list[tuple[float, float]] = []
    # Counter-clockwise; a chamfered corner becomes (arrive, leave) points.
    for key, corner, arrive, leave in (
        ("il", (r0, z0), (r0, z0 + c), (r0 + c, z0)),
        ("ol", (r1, z0), (r1 - c, z0), (r1, z0 + c)),
        ("oh", (r1, z1), (r1, z1 - c), (r1 - c, z1)),
        ("ih", (r0, z1), (r0 + c, z1), (r0, z1 - c)),
    ):
        pts += [arrive, leave] if key in cut else [corner]
    return Polygon(*pts, align=None)


def _insert_holes(holes: int, r_c: float, phase: float, z0: float, depth: float, d: float) -> Part:
    """Insert pockets on a circle, from ``z0`` up by ``depth`` (overshooting the face)."""
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    pocket = Cylinder(d / 2, depth + 1, align=up)
    return Part() + [
        Rot(0, 0, phase + i * 360 / holes) * Pos(r_c, 0, z0) * pocket for i in range(holes)
    ]


def _flip(top_z: float) -> Location:
    """Turn a part upside down about X so its face at ``top_z`` lands on Z=0 (involution)."""
    return Pos(0, 0, top_z) * Rot(180, 0, 0)


def _inner_halves(p: RacewayBearingParams, section: Sketch) -> tuple[Part, Part]:
    """Split an inner-race section (assembled position) into its glued halves.

    Cuts the channel and the squeeze-out groove at its inner corner, revolves, splits at
    the corner, adds the centring lip to the bottom half and the recess (snug, plus the
    sanding allowance) to the top half. Both halves stay in assembled position.
    """
    rw, b, zc = p.raceway, p.bore_d / 2, p.z_c
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    section -= rw.channel(zc)
    ax, e = rw.r - rw.h, GLUE_TRAP
    section -= Polygon((ax - e, zc), (ax, zc + e), (ax + e, zc), (ax, zc - e), align=None)
    race = _revolve(section)
    big = 2 * p.od
    bottom = race & (
        Pos(0, 0, zc) * Cylinder(big, big, align=(Align.CENTER, Align.CENTER, Align.MAX))
    )
    top = race & (Pos(0, 0, zc) * Cylinder(big, big, align=up))
    bottom += Pos(0, 0, zc) * (Cylinder(b + LIP_W, LIP_H, align=up) - Cylinder(b, LIP_H, align=up))
    s = fit(Fit.SNUG)
    top -= Pos(0, 0, zc) * Cylinder(b + LIP_W + s, LIP_H + s + SAND_ALLOWANCE, align=up)
    return bottom, top


def _rollers(p: RacewayBearingParams) -> list[Component]:
    rw = p.raceway
    roller = CrossRollerParams(d=p.roller_d, length=p.roller_length)
    step = 360 / p.roller_count
    return [
        Component(
            "cross-roller",
            roller,
            roller_location(rw, roller.length, i * step, crossed=bool(i % 2), z_c=p.z_c),
            label=f"roller-{i:02d}",
        )
        for i in range(p.roller_count)
    ]


# --- flanged bearing parts ----------------------------------------------------------


def _flanged_inner(p: CrossRollerBearingParams) -> tuple[Part, Part]:
    rw, b = p.raceway, p.bore_d / 2
    section = _chamfered_rect(b, p.od / 2, 0, p.inner_flange_t, "il ol")
    section += _chamfered_rect(b, rw.r - p.gap / 2, 0, p.inner_top_z)
    return _inner_halves(p, section)


@part(
    "cross-roller-inner-bottom",
    CrossRollerBearingParams,
    summary="Crossed-roller bearing: lower inner race with mounting flange (glued to top)",
    tags=("bearing",),
    variants=BEARING_VARIANTS,
)
def build_inner_bottom(p: CrossRollerBearingParams) -> Part:
    half, _ = _flanged_inner(p)
    if p.inner_holes:
        ins = heat_set_insert(p.screw)
        half -= _insert_holes(p.inner_holes, p.inner_hole_circle / 2, 0, -1, ins.depth, ins.hole_d)
    return half


@part(
    "cross-roller-inner-top",
    CrossRollerBearingParams,
    summary="Crossed-roller bearing: upper inner race half (glued to the bottom half)",
    tags=("bearing",),
    variants=BEARING_VARIANTS,
)
def build_inner_top(p: CrossRollerBearingParams) -> Part:
    _, half = _flanged_inner(p)
    return _flip(p.inner_top_z) * half


@part(
    "cross-roller-outer",
    CrossRollerBearingParams,
    summary="Crossed-roller bearing: outer race with mounting flange",
    tags=("bearing",),
    variants=BEARING_VARIANTS,
)
def build_outer(p: CrossRollerBearingParams) -> Part:
    rw = p.raceway
    section = _chamfered_rect(rw.r + p.gap / 2, p.od / 2, p.inner_flange_t + p.gap, p.height, "oh")
    section += _chamfered_rect(
        p.outer_flange_id / 2, p.od / 2, p.height - p.flange_t, p.height, "ih oh"
    )
    section -= rw.channel(p.z_c)
    outer = _revolve(section)
    if p.outer_holes:
        ins = heat_set_insert(p.screw)
        z0 = p.height - ins.depth
        phase = 180 / p.outer_holes  # between the inner holes' angles
        outer -= _insert_holes(
            p.outer_holes, p.outer_hole_circle / 2, phase, z0, ins.depth, ins.hole_d
        )
    return _flip(p.height) * outer


@assembly(
    "cross-roller-bearing",
    CrossRollerBearingParams,
    summary="Flanged crossed-roller bearing: races, glued inner halves and rollers",
    tags=("bearing",),
    variants=BEARING_VARIANTS,
)
def bearing(p: CrossRollerBearingParams) -> list[Component]:
    return [
        Component("cross-roller-inner-bottom", p, label="inner-bottom"),
        Component("cross-roller-inner-top", p, _flip(p.inner_top_z), label="inner-top"),
        Component("cross-roller-outer", p, _flip(p.height), label="outer"),
        *_rollers(p),
    ]


# --- plain bearing parts --------------------------------------------------------------


def _plain_inner(p: CrossRollerPlainParams) -> tuple[Part, Part]:
    rw, b = p.raceway, p.bore_d / 2
    section = _chamfered_rect(b, rw.r - p.gap / 2, 0, p.height, "il ih", c=p.chamfer)
    return _inner_halves(p, section)


@part(
    "cross-roller-plain-inner-bottom",
    CrossRollerPlainParams,
    summary="Plain crossed-roller bearing: lower inner race half (glued to top)",
    tags=("bearing",),
    variants=PLAIN_VARIANTS,
)
def build_plain_inner_bottom(p: CrossRollerPlainParams) -> Part:
    return _plain_inner(p)[0]


@part(
    "cross-roller-plain-inner-top",
    CrossRollerPlainParams,
    summary="Plain crossed-roller bearing: upper inner race half (glued to bottom)",
    tags=("bearing",),
    variants=PLAIN_VARIANTS,
)
def build_plain_inner_top(p: CrossRollerPlainParams) -> Part:
    return _flip(p.height) * _plain_inner(p)[1]


@part(
    "cross-roller-plain-outer",
    CrossRollerPlainParams,
    summary="Plain crossed-roller bearing: outer race (fits a housing bore)",
    tags=("bearing",),
    variants=PLAIN_VARIANTS,
)
def build_plain_outer(p: CrossRollerPlainParams) -> Part:
    rw = p.raceway
    section = _chamfered_rect(rw.r + p.gap / 2, p.od / 2, 0, p.height, "ol oh", c=p.chamfer)
    section -= rw.channel(p.z_c)
    return _revolve(section)


@assembly(
    "cross-roller-bearing-plain",
    CrossRollerPlainParams,
    summary="Plain crossed-roller bearing (no flanges or holes), like a commercial one",
    tags=("bearing",),
    variants=PLAIN_VARIANTS,
)
def plain_bearing(p: CrossRollerPlainParams) -> list[Component]:
    return [
        Component("cross-roller-plain-inner-bottom", p, label="inner-bottom"),
        Component("cross-roller-plain-inner-top", p, _flip(p.height), label="inner-top"),
        Component("cross-roller-plain-outer", p, label="outer"),
        *_rollers(p),
    ]
