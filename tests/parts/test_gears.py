"""Behavioural tests for the involute gear library (``core.gears``) and its parts."""

from __future__ import annotations

import math

import pytest
from build123d import Pos, Rot, Vector

from mod3l.core import get
from mod3l.core.assembly import get_assembly
from mod3l.core.gears import (
    HelicalGear,
    HerringboneGear,
    SpurGear,
    _inverse_involute,
    center_distance,
    involute,
    mesh_location,
)
from mod3l.core.printing import hole_d
from mod3l.parts.gears import GearPairParams
from mod3l.testing import has_cylinder

# --- math ---------------------------------------------------------------------------------


def test_inverse_involute_round_trips():
    for deg in (5, 20, 35):
        a = math.radians(deg)
        assert _inverse_involute(involute(a)) == pytest.approx(a, abs=1e-12)


def test_spur_dimensions_follow_module_and_teeth():
    g = SpurGear(module=2, n_teeth=30, profile_shift=0.25)
    assert g.pitch_d == pytest.approx(60)
    assert g.base_d == pytest.approx(60 * math.cos(math.radians(20)))
    assert g.tip_d == pytest.approx(60 + 2 * 2 * 1.25)
    assert g.root_d == pytest.approx(60 - 2 * 2 * 1.0)


def test_helical_pitch_uses_normal_module():
    g = HelicalGear(module=1.5, n_teeth=32, helix_angle=30)
    assert g.pitch_d == pytest.approx(1.5 * 32 / math.cos(math.radians(30)))
    assert g.transverse_pressure_angle > math.radians(g.pressure_angle)


def test_from_pitch_diameter_derives_module():
    g = HerringboneGear.from_pitch_diameter(60, 32, helix_angle=30, face_width=10)
    assert g.pitch_d == pytest.approx(60)
    assert g.module == pytest.approx(60 * math.cos(math.radians(30)) / 32)
    assert g.face_width == 10


def test_flank_is_continuous_at_the_fillet_junction():
    for g in (SpurGear(), SpurGear(n_teeth=8, bore=0)):  # tangent and undercut cases
        fil, inv = g.flank()
        assert fil[0, 0] == pytest.approx(g.root_d / 2)
        assert inv[-1, 0] == pytest.approx(g.tip_d / 2)
        r_j, th_j = fil[-1]
        assert th_j == pytest.approx(g.half_angle(r_j), abs=1e-9)
        assert (inv[0] == fil[-1]).all()


def test_small_pinion_is_undercut_and_shift_removes_it():
    # An undercut tooth necks in below the involute: the fillet dips narrower than the
    # junction. Without undercut the tooth only widens from the junction to the root.
    # Undercut-free needs x ≥ (17 − z)/17 at 20°.
    plain = SpurGear(n_teeth=10, bore=0).flank()[0]
    shifted = SpurGear(n_teeth=14, profile_shift=0.2, bore=0).flank()[0]
    assert plain[:, 1].min() < plain[-1, 1] - 1e-3
    assert shifted[:, 1].min() == pytest.approx(shifted[-1, 1], abs=1e-9)


# --- solids -------------------------------------------------------------------------------


def test_size_follows_params():
    g = SpurGear(module=2, n_teeth=20, face_width=7, bore=6, bore_fit="sliding")
    shape = g.build()
    assert has_cylinder(shape, hole_d(6, "sliding") / 2)
    bb = shape.bounding_box()
    assert pytest.approx(g.tip_d, abs=1e-3) == bb.size.X  # tooth 0 on +X, tooth 10 on -X
    assert pytest.approx(7, abs=1e-6) == bb.size.Z
    assert pytest.approx(0, abs=1e-6) == bb.min.Z


def test_volume_is_profile_area_times_width():
    g = SpurGear(chamfer=0, bore=0)
    # rel 1e-5: OCCT integrates the spline face's area only to ~3e-6.
    assert g.build().volume == pytest.approx(g.profile().area * g.face_width, rel=1e-5)


def test_tip_chamfer_is_45_degrees_at_both_faces():
    g = SpurGear(chamfer=0.5)
    shape, r_tip, c, h = g.build(), g.tip_d / 2, g.chamfer, g.face_width
    for z_face, inward in ((0, 1), (h, -1)):
        assert not shape.is_inside(Vector(r_tip - c / 2, 0, z_face + inward * c / 4))
        assert shape.is_inside(Vector(r_tip - c / 2, 0, z_face + inward * c * 3 / 4))
        assert shape.is_inside(Vector(r_tip - 0.01, 0, z_face + inward * (c + 0.02)))


def _tooth_at(shape, g, angle_deg, z):
    a = math.radians(angle_deg)
    r = g.pitch_d / 2
    return shape.is_inside(Vector(r * math.cos(a), r * math.sin(a), z))


def test_helix_hand_sets_twist_direction():
    assert HelicalGear(hand="left").twist(8) == -HelicalGear(hand="right").twist(8)
    g = HelicalGear(hand="right", helix_angle=30)
    t = g.twist(g.face_width)
    assert t > 0  # right hand climbs counter-clockwise
    shape, space = g.build(), 180 / g.n_teeth
    top = g.face_width - 1e-3
    assert _tooth_at(shape, g, 0, 1e-3)
    assert _tooth_at(shape, g, t, top)
    assert not _tooth_at(shape, g, t + space, top)


# --- meshing ------------------------------------------------------------------------------


def _overlap_and_gap(a, b, turns):
    sa, sb = a.build(), b.build()
    worst, gap = 0.0, math.inf
    for turn in turns:
        pa, pb = Rot(0, 0, turn) * sa, mesh_location(a, b, turn=turn) * sb
        common = pa & pb
        vol = common.volume if common is not None else 0.0
        worst = max(worst, vol)
        gap = min(gap, pa.distance_to(pb) if vol == 0 else 0.0)
    return worst, gap


def test_zero_backlash_spur_pair_is_conjugate():
    a, b = SpurGear(n_teeth=12, bore=0, backlash=0), SpurGear(n_teeth=30, bore=0, backlash=0)
    overlap, gap = _overlap_and_gap(a, b, [0, 15])  # tooth centred, and half a pitch on
    assert overlap < 1e-6
    assert gap == pytest.approx(0, abs=1e-4)  # flanks touch: involutes in contact


def test_moving_closer_than_center_distance_interferes():
    a, b = SpurGear(n_teeth=12, bore=0, backlash=0), SpurGear(n_teeth=30, bore=0, backlash=0)
    loc = Pos(-0.05, 0, 0) * mesh_location(a, b)
    assert (a.build() & loc * b.build()).volume > 1e-3


def test_default_backlash_gives_running_clearance():
    a, b = SpurGear(n_teeth=12, bore=0), SpurGear(n_teeth=30, bore=0)
    overlap, gap = _overlap_and_gap(a, b, [0])
    # Centred mesh: the circumferential thinning splits across both flanks, normal to them.
    expected = (a.backlash + b.backlash) * math.cos(a.transverse_pressure_angle) / 2
    assert overlap == 0
    assert gap == pytest.approx(expected, abs=0.005)


def test_center_distance():
    a, b = SpurGear(n_teeth=12), SpurGear(n_teeth=30)
    assert center_distance(a, b) == pytest.approx((a.pitch_d + b.pitch_d) / 2)
    shifted = SpurGear(n_teeth=12, profile_shift=0.3)
    assert center_distance(shifted, b) > center_distance(a, b)


@pytest.mark.parametrize(
    "a, b",
    [
        (SpurGear(module=1), SpurGear(module=1.5)),
        (SpurGear(), HelicalGear()),
        (HelicalGear(), HelicalGear()),  # same hand
        (HelicalGear(helix_angle=20), HelicalGear(hand="left")),
    ],
)
def test_center_distance_rejects_gears_that_cannot_mesh(a, b):
    with pytest.raises(ValueError):
        center_distance(a, b)


def test_gear_pair_assembly_places_gear_at_center_distance():
    p = GearPairParams(kind="helical")
    pinion, gear = p.gears()
    assert (pinion.hand, gear.hand) == ("right", "left")
    comps = get_assembly("gear-pair").components(p)
    assert pytest.approx(center_distance(pinion, gear)) == comps[1].location.position.X


# --- validation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cls, bad",
    [
        (SpurGear, {"module": 0}),
        (SpurGear, {"n_teeth": 5}),
        (SpurGear, {"pressure_angle": 40}),
        (SpurGear, {"backlash": -0.1}),
        (SpurGear, {"chamfer": 2.0}),
        (SpurGear, {"face_width": 1.0}),
        (SpurGear, {"bore": 30}),
        (SpurGear, {"bore_fit": "wobbly"}),
        (SpurGear, {"profile_shift": 1.0}),  # pointed teeth
        (HelicalGear, {"helix_angle": 0}),
        (HelicalGear, {"helix_angle": 50}),
        (HelicalGear, {"hand": "up"}),
        (GearPairParams, {"kind": "worm"}),
    ],
)
def test_invalid_params_raise(cls, bad):
    with pytest.raises(ValueError):
        cls(**bad)


def test_parts_registered_with_gear_classes_as_params():
    assert get("spur-gear").params_cls is SpurGear
    assert get("herringbone-gear").params_cls is HerringboneGear
