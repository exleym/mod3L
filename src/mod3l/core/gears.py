"""Involute gears: spur, helical and herringbone, as parameter objects that build themselves.

Each gear type is a frozen dataclass of its defining parameters. Construct one, then
call :meth:`Gear.build`::

    g = HerringboneGear(module=1.5, n_teeth=32, helix_angle=30, face_width=10)
    g.pitch_d     # 55.4 (derived: m·z / cos β)
    part = g.build()

The classes double as registered-part params (see ``mod3l.parts.gears``), so every field
has a default and an attribute docstring, and validation happens in ``__post_init__``.

**Geometry.** The transverse tooth profile is the one a standard rack cutter (ISO 53:
addendum 1·m, dedendum 1.25·m, tip radius 0.38·m) generates: an involute flank down to
the form circle, then the trochoidal root fillet that the cutter's rounded tip sweeps.
Low tooth counts come out undercut exactly as a hobbed gear would, so nothing special is
needed below 17 teeth; ``profile_shift`` > 0 removes the undercut. Helical gears are that
profile swept along a true helix (in Fusion terms: a coil-guided sweep, not a loft).

**Conventions.** Gear axis is +Z, the part rests on Z=0 (print orientation: flat on the
bed), tooth 0 is centred on +X. ``module`` is the *normal* module, as on a hob or a
catalogue gear: helical gears that mesh share the normal module and helix angle and have
opposite hands. Printed teeth are thinned by ``backlash`` so a meshed pair runs free at
the theoretical centre distance (:func:`center_distance`).
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Self

import numpy as np
from build123d import (
    Axis,
    Cylinder,
    Edge,
    Face,
    Location,
    Part,
    Plane,
    Polyline,
    Pos,
    Rot,
    Solid,
    Spline,
    ThreePointArc,
    Wire,
    make_face,
    revolve,
)

from mod3l.core.interfaces import DriveInterface
from mod3l.core.printing import PRINTER, Fit, fit, hole_d

#: Basic rack (ISO 53 profile A), in units of the normal module.
ADDENDUM = 1.0
DEDENDUM = 1.25
TIP_RADIUS = 0.38

_FLANK_POINTS = 16  # spline interpolation points per flank segment (sub-micron error)


def involute(a: float) -> float:
    """The involute function inv α = tan α − α (radians)."""
    return math.tan(a) - a


def _inverse_involute(v: float) -> float:
    """α such that inv α = v (Newton; converges in a handful of steps for gear angles)."""
    a = (3 * v) ** (1 / 3)  # inv α ≈ α³/3 for small α
    for _ in range(50):
        step = (involute(a) - v) / math.tan(a) ** 2
        a -= step
        if abs(step) < 1e-14:
            break
    return a


@dataclass(frozen=True)
class Gear(ABC):
    """Common parameters and geometry of a cylindrical involute gear.

    Subclasses decide how the transverse profile becomes a solid (:meth:`_extrude`).
    """

    module: float = 1.5
    """Normal module m (mm): tooth size. Meshing gears share it. Spur pitch Ø = m·z."""
    n_teeth: int = 24
    """Number of teeth z."""
    pressure_angle: float = 20.0
    """Normal pressure angle (°). 20° is standard; meshing gears share it."""
    face_width: float = 8.0
    """Axial length of the teeth (mm)."""
    profile_shift: float = 0.0
    """Profile shift coefficient x (× module). Positive thickens the tooth root and
    removes undercut on small pinions; also changes the centre distance."""
    backlash: float = fit(Fit.SNUG)
    """Tooth thinning per gear (mm, along the pitch circle). A meshed pair's backlash is
    the sum of both gears' values. Starting point for printed PETG, not yet calibrated."""
    bore: float = 5.0
    """Nominal shaft diameter (mm), 0 for none. Modelled at ``hole_d(bore, bore_fit)``."""
    bore_fit: str = "snug"
    """Fit class of the bore on its shaft (see ``printing.Fit``)."""
    chamfer: float = 0.5
    """45° chamfer on the tooth tips at both faces (mm), 0 for none. Breaks the sharp
    corners and keeps the first layer's elephant's foot out of the mesh."""
    interface: str = ""
    """Drive interface socket ("small", "medium" or "large"; "" for none): a lug pocket
    in the top face with countersunk screws from the bed face. See ``core.interfaces``."""
    interface_thread: str = "M3"
    """Screw thread of the interface's countersunk screws (the hub holds matching inserts)."""

    def __post_init__(self) -> None:
        name = type(self).__name__
        if self.module <= 0:
            raise ValueError(f"{name}: module must be > 0, got {self.module}")
        if self.n_teeth < 6:
            raise ValueError(f"{name}: n_teeth must be ≥ 6, got {self.n_teeth}")
        if not 10 <= self.pressure_angle <= 35:
            raise ValueError(f"{name}: pressure_angle {self.pressure_angle}° outside 10–35°")
        if self.backlash < 0:
            raise ValueError(f"{name}: backlash must be ≥ 0, got {self.backlash}")
        if self.chamfer < 0 or self.chamfer > self.module:
            raise ValueError(f"{name}: chamfer {self.chamfer} must be within 0–module")
        if self.face_width < 2 * self.chamfer + PRINTER.min_wall:
            raise ValueError(
                f"{name}: face_width {self.face_width} too small for {self.chamfer} chamfers"
            )
        Fit(self.bore_fit)  # raises ValueError for an unknown fit
        if self.bore < 0:
            raise ValueError(f"{name}: bore must be ≥ 0, got {self.bore}")
        if self.root_d <= 0:
            raise ValueError(f"{name}: profile_shift {self.profile_shift} leaves no root")
        rim = (self.root_d - self.bore_d) / 2
        if rim < 2 * PRINTER.min_wall:
            raise ValueError(
                f"{name}: bore Ø{self.bore_d:.2f} leaves a {rim:.2f} mm rim under the teeth "
                f"(need ≥ {2 * PRINTER.min_wall:.2f}); use a smaller bore or more teeth"
            )
        tip = self.tip_thickness
        if tip < PRINTER.nozzle:
            raise ValueError(
                f"{name}: teeth are {tip:.2f} mm wide at the tip (pointed; need ≥ "
                f"{PRINTER.nozzle}); reduce profile_shift or pressure_angle"
            )
        if self.interface:
            self._check_interface(name)

    @property
    def drive(self) -> DriveInterface | None:
        """The drive interface this gear's socket takes, if any."""
        return DriveInterface(self.interface, self.interface_thread) if self.interface else None

    def _check_interface(self, name: str) -> None:
        iface = self.drive
        assert iface is not None
        rim = self.root_d / 2 - iface.socket_r
        if rim < 2 * PRINTER.min_wall:
            raise ValueError(
                f"{name}: {self.interface} interface (Ø{2 * iface.socket_r:.1f}) leaves a "
                f"{rim:.2f} mm rim under the teeth; use more teeth, a bigger module or a "
                "smaller interface"
            )
        floor = self.face_width - iface.spec.depth
        if floor < iface.min_floor():
            raise ValueError(
                f"{name}: face_width {self.face_width} leaves a {floor:.2f} mm floor under "
                f"the {self.interface} socket (need ≥ {iface.min_floor():.2f} for countersinks)"
            )
        r_b = iface.spec.bolt_circle_d / 2
        if self.bore_d / 2 > r_b - iface.countersink_r - 2 * PRINTER.min_wall:
            raise ValueError(f"{name}: bore Ø{self.bore_d:.2f} runs into the interface screws")

    @classmethod
    def from_pitch_diameter(cls, pitch_d: float, n_teeth: int, **params: object) -> Self:
        """The gear with ``n_teeth`` on a pitch circle of ``pitch_d`` (module is derived)."""
        helix = float(params.get("helix_angle", getattr(cls, "helix_angle", 0.0)))  # type: ignore[arg-type]
        module = pitch_d * math.cos(math.radians(helix)) / n_teeth
        return cls(module=module, n_teeth=n_teeth, **params)  # type: ignore[arg-type]

    # --- derived geometry (transverse plane unless stated) ------------------------------

    def _helix_deg(self) -> float:
        return 0.0

    @property
    def beta(self) -> float:
        """Helix angle at the pitch circle (radians, unsigned)."""
        return math.radians(self._helix_deg())

    @property
    def transverse_module(self) -> float:
        return self.module / math.cos(self.beta)

    @property
    def transverse_pressure_angle(self) -> float:
        """Radians."""
        return math.atan(math.tan(math.radians(self.pressure_angle)) / math.cos(self.beta))

    @property
    def pitch_d(self) -> float:
        return self.transverse_module * self.n_teeth

    @property
    def base_d(self) -> float:
        return self.pitch_d * math.cos(self.transverse_pressure_angle)

    @property
    def tip_d(self) -> float:
        return self.pitch_d + 2 * self.module * (ADDENDUM + self.profile_shift)

    @property
    def root_d(self) -> float:
        return self.pitch_d - 2 * self.module * (DEDENDUM - self.profile_shift)

    @property
    def bore_d(self) -> float:
        return hole_d(self.bore, self.bore_fit) if self.bore > 0 else 0.0

    @property
    def tooth_thickness(self) -> float:
        """Transverse tooth thickness along the pitch circle, after backlash thinning."""
        a_t = self.transverse_pressure_angle
        return (
            math.pi * self.transverse_module / 2
            + 2 * self.profile_shift * self.module * math.tan(a_t)
            - self.backlash
        )

    def half_angle(self, r: float) -> float:
        """Half the angle the tooth subtends at radius ``r`` on the involute flank."""
        rb = self.base_d / 2
        a_r = math.acos(min(1.0, rb / r))
        rp = self.pitch_d / 2
        return (
            self.tooth_thickness / (2 * rp)
            + involute(self.transverse_pressure_angle)
            - (involute(a_r))
        )

    @property
    def tip_thickness(self) -> float:
        """Chordal-ish tooth width at the tip circle (arc length)."""
        return self.tip_d * self.half_angle(self.tip_d / 2)

    # --- profile ------------------------------------------------------------------------

    def flank(self) -> tuple[np.ndarray, np.ndarray]:
        """One flank as ``(fillet, involute)`` arrays of ``(r, half_angle)`` rows.

        The fillet runs from the root circle up to the junction with the involute; the
        involute from there to the tip circle. Half-angle is measured from the tooth's
        centre line.
        """
        z, m = self.n_teeth, self.module
        a = self.transverse_pressure_angle
        r = self.pitch_d / 2
        rb = self.base_d / 2

        # Rack cutter in the transverse plane, gear centre at the origin, rolling line
        # y = r. Its tooth (which cuts one tooth space) is centred on x = 0.
        w = math.pi * self.transverse_module - self.tooth_thickness  # width at rolling line
        y_tip = self.root_d / 2
        half_tip = w / 2 - (r - y_tip) * math.tan(a)  # half-width of the cutter's tip flat
        rho = min(TIP_RADIUS * m, half_tip * math.cos(a) / (1 - math.sin(a)))
        y_t = y_tip + rho * (1 - math.sin(a))  # where the tip round meets the straight flank
        x_c = w / 2 - (r - y_t) * math.tan(a) - rho * math.cos(a)
        y_c = y_tip + rho  # tip-round centre

        def fillet(phi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            """Envelope of the tip round as the rack rolls ``r·φ`` and the gear turns φ."""
            xx = x_c + r * phi
            d = np.hypot(xx, r - y_c)
            px = xx + rho * xx / d
            py = y_c - rho * (r - y_c) / d
            gx = np.cos(phi) * px - np.sin(phi) * py
            gy = np.sin(phi) * px + np.cos(phi) * py
            return np.hypot(gx, gy), math.pi / z - np.arctan2(gx, gy)

        phi0 = -x_c / r  # tip-round centre straight over the gear centre: the root point
        phi_t = ((r - y_c) / math.tan(a) - x_c) / r  # generates the straight-flank junction
        lever = r * math.sin(a) - (r - y_t) / math.sin(a)  # junction on the line of action
        if lever < 0:  # undercut: the fillet crosses the involute rather than meeting it
            phis = np.linspace(phi0, phi_t, 400)
            rr, th = fillet(phis)
            inv_th = np.array([self.half_angle(x) for x in rr])
            cut = np.nonzero((rr > rb) & (th >= inv_th))[0]
            if len(cut) == 0:
                raise ValueError(f"{type(self).__name__}: undercut swallows the flank")
            lo, hi = phis[cut[0] - 1], phis[cut[0]]
            for _ in range(60):
                mid = (lo + hi) / 2
                rm, tm = fillet(np.array([mid]))
                if rm[0] > rb and tm[0] >= self.half_angle(rm[0]):
                    hi = mid
                else:
                    lo = mid
            phi_t = hi
        f_r, f_th = fillet(np.linspace(phi0, phi_t, _FLANK_POINTS))
        r_j = float(f_r[-1])

        a0 = math.acos(min(1.0, rb / r_j))
        a1 = math.acos(rb / (self.tip_d / 2))
        i_r = rb / np.cos(np.linspace(a0, a1, _FLANK_POINTS))
        i_r[0], i_r[-1] = r_j, self.tip_d / 2
        i_th = np.array([self.half_angle(x) for x in i_r])
        i_th[0] = f_th[-1]  # join exactly (they agree to ~1e-9 when tangent)
        return np.column_stack([f_r, f_th]), np.column_stack([i_r, i_th])

    def profile(self) -> Face:
        """The transverse section (all teeth, no bore) on the XY plane."""
        fil, inv = self.flank()
        rising = np.vstack([fil, inv[1:]])
        split = len(fil) - 1  # index of the fillet/involute junction in ``rising``
        z = self.n_teeth
        r_tip, r_root = self.tip_d / 2, self.root_d / 2
        root_gap = 2 * math.pi / z - 2 * fil[0, 1]  # angular width of the root land

        def pts(c: float, side: int) -> list[tuple[float, float]]:
            ang = c + side * rising[:, 1]
            return list(zip(rising[:, 0] * np.cos(ang), rising[:, 0] * np.sin(ang), strict=True))

        edges: list[Edge] = []
        for k in range(z):
            c = 2 * math.pi * k / z
            up = pts(c, -1)  # clockwise flank, root → tip
            down = pts(c, +1)[::-1]  # counter-clockwise flank, tip → root
            edges += [Spline(*up[: split + 1]), Spline(*up[split:])]
            edges.append(ThreePointArc(up[-1], (r_tip * math.cos(c), r_tip * math.sin(c)), down[0]))
            n = len(down)
            edges += [Spline(*down[: n - split]), Spline(*down[n - split - 1 :])]
            if root_gap > 1e-9:
                mid = c + math.pi / z
                nxt = pts(2 * math.pi * (k + 1) / z, -1)[0] if k < z - 1 else None
                end = nxt if nxt is not None else edges[0].start_point()
                edges.append(
                    ThreePointArc(down[-1], (r_root * math.cos(mid), r_root * math.sin(mid)), end)
                )
        return Face(Wire(edges))

    # --- solid --------------------------------------------------------------------------

    @abstractmethod
    def _extrude(self, section: Face) -> Part:
        """Turn the transverse section into the toothed solid from Z=0 to ``face_width``."""

    def build(self) -> Part:
        """The printable gear: teeth, tip chamfers, bore and interface socket, on Z=0."""
        body = self._extrude(self.profile())
        if self.chamfer > 0:
            body &= self._chamfer_envelope()
        if self.bore > 0:
            body -= Pos(0, 0, self.face_width / 2) * Cylinder(self.bore_d / 2, self.face_width + 2)
        if self.drive is not None:
            body -= self.drive.socket(self.face_width)
        return body

    def _chamfer_envelope(self) -> Part:
        """Solid of revolution that trims the tooth tips with 45° chamfers at both faces.

        Its cylinder sits outside the tip circle so no face of it coincides with a tooth
        face; only the cones cut.
        """
        r, c, h = self.tip_d / 2, self.chamfer, self.face_width
        e = min(1.0, (h - 2 * c) / 2)
        outline = Polyline(
            (0, -e),
            (r - c - e, -e),
            (r + e, c + e),
            (r + e, h - c - e),
            (r - c - e, h + e),
            (0, h + e),
            close=True,
        )
        return revolve(make_face(Plane.XZ * outline), Axis.Z)


@dataclass(frozen=True)
class SpurGear(Gear):
    """Straight-cut involute gear."""

    def _extrude(self, section: Face) -> Part:
        return Part([Solid.extrude(section, (0, 0, self.face_width))])


@dataclass(frozen=True)
class HelicalGear(Gear):
    """Involute gear with teeth on a helix. Mesh with an opposite-hand gear."""

    helix_angle: float = 15.0
    """Helix angle at the pitch circle (°). More is quieter and stronger but pushes
    harder axially; above 45° the flanks overhang."""
    hand: str = "right"
    """Helix hand: "right" (teeth climb counter-clockwise viewed from +Z) or "left"."""

    def __post_init__(self) -> None:
        if not 0 < self.helix_angle <= 45:
            raise ValueError(
                f"{type(self).__name__}: helix_angle {self.helix_angle}° not in (0, 45]"
            )
        if self.hand not in ("right", "left"):
            raise ValueError(f"{type(self).__name__}: hand must be 'right' or 'left'")
        super().__post_init__()

    def _helix_deg(self) -> float:
        return self.helix_angle

    def twist(self, length: float) -> float:
        """Signed rotation of the teeth over an axial ``length`` (°); + is counter-clockwise."""
        turn = math.degrees(length * math.tan(self.beta) / (self.pitch_d / 2))
        return turn if self.hand == "right" else -turn

    def _helix(self, section: Face, length: float, twist: float) -> Solid:
        return Solid.extrude_linear_with_rotation(section, (0, 0, 0), (0, 0, length), twist)

    def _extrude(self, section: Face) -> Part:
        return Part([self._helix(section, self.face_width, self.twist(self.face_width))])


@dataclass(frozen=True)
class HerringboneGear(HelicalGear):
    """Two helical halves of opposite hand: no net axial thrust, self-centring in mesh.

    ``hand`` is the lower half's; the upper half mirrors it about the mid-plane.
    """

    helix_angle: float = 30.0
    """Helix angle of each half at the pitch circle (°). The halves' thrust cancels, so
    herringbones run steeper than single helicals; above 45° the flanks overhang."""

    def _extrude(self, section: Face) -> Part:
        half = self.face_width / 2
        t = self.twist(half)
        lower = self._helix(section, half, t)
        upper = Pos(0, 0, half) * Rot(0, 0, t) * self._helix(section, half, -t)
        return Part([lower.fuse(upper, glue=True).clean()])  # halves share one face


def center_distance(a: Gear, b: Gear) -> float:
    """Centre distance at which two external gears mesh with zero backlash before thinning.

    Includes profile shift (working pressure angle). The gears' own ``backlash`` thinning
    then gives the running clearance at exactly this distance.
    """
    if type(a) is not type(b):
        raise ValueError(f"cannot mesh {type(a).__name__} with {type(b).__name__}")
    if not math.isclose(a.module, b.module) or not math.isclose(a.pressure_angle, b.pressure_angle):
        raise ValueError("meshing gears need the same module and pressure angle")
    if (
        isinstance(a, HelicalGear)
        and isinstance(b, HelicalGear)
        and (not math.isclose(a.helix_angle, b.helix_angle) or a.hand == b.hand)
    ):
        raise ValueError("helical gears mesh at the same helix angle with opposite hands")
    a_t = a.transverse_pressure_angle
    inv_w = involute(a_t) + 2 * math.tan(math.radians(a.pressure_angle)) * (
        a.profile_shift + b.profile_shift
    ) / (a.n_teeth + b.n_teeth)
    a_w = _inverse_involute(inv_w)
    return (a.pitch_d + b.pitch_d) / 2 * math.cos(a_t) / math.cos(a_w)


def mesh_location(a: Gear, b: Gear, direction: float = 0.0, turn: float = 0.0) -> Location:
    """Where to put gear ``b`` so it meshes with gear ``a`` (at the origin, unrotated).

    ``direction`` is the bearing of ``b``'s centre from ``a``'s (°). ``turn`` rotates ``a``
    by that much (°) and ``b`` by the matching rolling amount, for animating or checking
    the mesh at other positions; apply ``Rot(0, 0, turn)`` to ``a`` yourself.
    """
    d = math.radians(direction)
    ratio = a.n_teeth / b.n_teeth
    # b's tooth spaces sit at odd multiples of π/z_b; line one up with a's tooth on the
    # line of centres, then roll by the ratio.
    spin = math.degrees(d + math.pi + d * ratio - math.pi / b.n_teeth) - turn * ratio
    dist = center_distance(a, b)
    return Location((dist * math.cos(d), dist * math.sin(d), 0)) * Rot(0, 0, spin)
