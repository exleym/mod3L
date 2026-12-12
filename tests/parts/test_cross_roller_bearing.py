import itertools
import math

import pytest
from build123d import Align, Cylinder, Pos, Vector

from mod3l.core.assembly import get_assembly
from mod3l.core.printing import Fit, fit, heat_set_insert, hole_d
from mod3l.core.registry import get
from mod3l.parts.cross_roller_bearing import (
    LIP_H,
    SAND_ALLOWANCE,
    CrossRollerArcKitParams,
    CrossRollerArcParams,
    CrossRollerBearingParams,
    CrossRollerParams,
    CrossRollerPlainParams,
    Raceway,
    pitch_d,
    roller_location,
)
from mod3l.testing import assert_bbox, has_cylinder

ROLLER = get("cross-roller")
ARC = get("cross-roller-arc")
KIT = get_assembly("cross-roller-arc-kit")


# --- raceway geometry -------------------------------------------------------------


def test_raceway_square_channel_dimensions():
    rw = Raceway(pitch_d=70, roller_d=8, clearance=0.2, land=2)
    assert rw.side == pytest.approx(8.4)
    assert rw.h == pytest.approx(8.4 / math.sqrt(2))
    assert rw.height == pytest.approx(2 * (2 + rw.h))
    assert rw.channel().area == pytest.approx(rw.side**2)


def test_running_gap_exceeds_ring_shift():
    """Each roller set closes its full 2c along a 45° normal: rings shift ±2√2·c."""
    rw = Raceway(pitch_d=70, roller_d=8, clearance=0.2, land=2)
    assert rw.max_shift == pytest.approx(2 * math.sqrt(2) * 0.2)
    assert rw.gap == pytest.approx(rw.max_shift + fit(Fit.LOOSE))


# --- roller -----------------------------------------------------------------------


def test_roller_size_follows_params():
    assert_bbox(ROLLER.build(), (8, 8, 7.6))
    assert_bbox(ROLLER.build(d=6, length=5), (6, 6, 5))


def test_roller_is_round_with_chamfered_ends():
    p = CrossRollerParams()
    shape = ROLLER.build(p)
    assert has_cylinder(shape, p.d / 2)
    plain = math.pi * (p.d / 2) ** 2 * p.length
    assert shape.volume < plain
    assert ROLLER.build(chamfer=0).volume == pytest.approx(plain, rel=1e-6)


@pytest.mark.parametrize(
    "kw", [{"length": 9}, {"length": 0}, {"chamfer": -0.1}, {"chamfer": 2.5}, {"d": 1}]
)
def test_roller_invalid_params(kw):
    with pytest.raises(ValueError):
        CrossRollerParams(**kw)


# --- arc --------------------------------------------------------------------------


def test_arc_height_and_radial_extent():
    p = CrossRollerArcParams()
    shape = ARC.build(p)
    bb = shape.bounding_box()
    assert pytest.approx(p.raceway.height, abs=1e-3) == bb.size.Z
    assert pytest.approx(p.r_outer, abs=1e-3) == bb.max.X
    half = math.radians(p.angle / 2)
    assert pytest.approx(2 * p.r_outer * math.sin(half), abs=1e-3) == bb.size.Y


def test_arc_channel_is_open_at_the_ends():
    """A point at the channel centre on the end plane is empty, so rollers slide in."""
    p = CrossRollerArcParams()
    shape = ARC.build(p)
    a = math.radians(p.angle / 2)
    rw = p.raceway
    end_centre = Vector(rw.r * math.cos(a), rw.r * math.sin(a), rw.z_c)
    assert not shape.is_inside(end_centre)
    assert shape.is_inside(Vector(p.r_inner + 1, 0, rw.z_c))


def test_arc_rings_fused_below_gap_open_above():
    p = CrossRollerArcParams(labels=False)
    shape = ARC.build(p)
    rw = p.raceway
    assert shape.is_inside(Vector(rw.r, 0, rw.land / 2))  # fused below the channel
    assert not shape.is_inside(Vector(rw.r, 0, rw.height - rw.land / 2))  # gap above


def test_clearance_widens_channel():
    tight = ARC.build(clearance=0.15, labels=False)
    loose = ARC.build(clearance=0.25, labels=False)
    # Taller ring and bigger channel; compare channel area via the section difference.
    assert loose.bounding_box().size.Z > tight.bounding_box().size.Z


def test_label_removes_material():
    assert ARC.build(labels=True).volume < ARC.build(labels=False).volume


@pytest.mark.parametrize(
    "kw",
    [
        {"clearance": -0.1},
        {"wall": 0.5},
        {"land": 0.5},
        {"pitches": 0},
        {"pitches": 9},
        {"roller_count": 15},
    ],
)
def test_arc_invalid_params(kw):
    with pytest.raises(ValueError):
        CrossRollerArcParams(**kw)


# --- kit: rollers in the channel --------------------------------------------------


def test_kit_holds_rollers_at_bearing_pitch():
    placed = KIT.build()
    rollers = [pl for pl in placed if pl.part == "cross-roller"]
    assert len(rollers) == CrossRollerArcParams().pitches


@pytest.mark.parametrize("clearance", [0.15, 0.2, 0.25])
def test_rollers_centred_in_channel_with_clearance(clearance):
    placed = KIT.build(clearance=clearance)
    arc = next(pl.shape for pl in placed if pl.part == "cross-roller-arc")
    for pl in placed:
        if pl.part == "cross-roller":
            assert pl.shape.distance_to(arc) == pytest.approx(clearance, abs=1e-3)


def test_full_length_roller_ends_lose_clearance_to_the_outer_race():
    """8x8 (steel-pin size) fits a 24-roller raceway, but its ends sit closer than the clearance."""
    p = CrossRollerArcParams(roller_count=24, clearance=0.2)
    arc = ARC.build(p)
    roller = ROLLER.build(length=8.0)
    gap = (roller_location(p.raceway, 8.0, 0, crossed=False) * roller).distance_to(arc)
    assert 0.05 < gap < p.clearance


def test_neighbouring_rollers_share_the_slack():
    p = CrossRollerArcKitParams()
    rollers = [pl.shape for pl in KIT.build(p) if pl.part == "cross-roller"]
    expected = CrossRollerArcParams().roller_slack / p.roller_count
    for a, b in itertools.pairwise(rollers):
        assert a.distance_to(b) == pytest.approx(expected, abs=1e-3)


def test_kit_roller_count_must_be_even():
    with pytest.raises(ValueError):
        CrossRollerArcKitParams(roller_count=23)


# --- bearings (flanged and plain) --------------------------------------------------------------

ABOVE = (Align.CENTER, Align.CENTER, Align.MIN)
BEARING = get_assembly("cross-roller-bearing")
OUTER = get("cross-roller-outer")
INNER_BOTTOM = get("cross-roller-inner-bottom")
INNER_TOP = get("cross-roller-inner-top")


PLAIN = get_assembly("cross-roller-bearing-plain")
PLAIN_OUTER = get("cross-roller-plain-outer")
PLAIN_INNER_BOTTOM = get("cross-roller-plain-inner-bottom")


@pytest.fixture(scope="module", params=["cross-roller-bearing", "cross-roller-bearing-plain"])
def assembled(request):
    """Each bearing (flanged, plain) with default params, assembled: (params, {label: shape})."""
    asm = get_assembly(request.param)
    p = asm.default_params()
    return p, {pl.label: pl.shape for pl in asm.build(p)}


def test_pitch_grows_with_roller_count():
    pitches = [pitch_d(n, 8.0, 7.6) for n in (12, 14, 16, 20, 24)]
    assert pitches == sorted(pitches)


@pytest.mark.parametrize("slack", [2.0, 3.0, 4.8])
def test_pitch_leaves_the_requested_total_slack(slack):
    """Neighbouring rollers end up slack/n apart, so the set has `slack` of play in all."""
    n = 16
    rw = Raceway(pitch_d(n, 8.0, 7.6, slack), 8.0, 0.0, 0.0)
    roller = ROLLER.build()
    a = roller_location(rw, 7.6, 0, crossed=False) * roller
    b = roller_location(rw, 7.6, 360 / n, crossed=True) * roller
    assert n * a.distance_to(b) == pytest.approx(slack, abs=1e-3)


def test_less_slack_means_smaller_pitch():
    assert pitch_d(16, 8.0, 7.6, 2.0) < pitch_d(16, 8.0, 7.6, 4.0)


def test_pitch_rejects_odd_roller_count():
    with pytest.raises(ValueError):
        pitch_d(15, 8.0, 7.6)
    with pytest.raises(ValueError):
        pitch_d(16, 8.0, 7.6, 0.0)


def test_assembled_envelope_is_round_numbers(assembled):
    p, shapes = assembled
    races = [shapes["outer"], shapes["inner-bottom"], shapes["inner-top"]]
    bb = races[0].bounding_box().add(races[1].bounding_box())
    assert pytest.approx((p.od, p.od, p.height), abs=1e-3) == (bb.size.X, bb.size.Y, bb.size.Z)


def test_bore_fits_a_one_inch_tube_snug():
    p = CrossRollerBearingParams()
    assert p.bore_d == pytest.approx(hole_d(25.4, Fit.SNUG))
    assert has_cylinder(INNER_BOTTOM.build(p), p.bore_d / 2)
    assert has_cylinder(INNER_TOP.build(p), p.bore_d / 2)


def test_every_roller_has_the_channel_clearance(assembled):
    p, shapes = assembled
    for label, roller in shapes.items():
        if label.startswith("roller"):
            assert roller.distance_to(shapes["outer"]) == pytest.approx(p.clearance, abs=1e-3)
            to_inner = min(roller.distance_to(shapes[k]) for k in ("inner-bottom", "inner-top"))
            assert to_inner == pytest.approx(p.clearance, abs=1e-3)


def test_races_keep_exactly_the_running_gap(assembled):
    p, shapes = assembled
    for inner in ("inner-bottom", "inner-top"):
        assert shapes["outer"].distance_to(shapes[inner]) == pytest.approx(p.gap, abs=1e-3)


def test_inner_halves_seat_on_each_other(assembled):
    _, shapes = assembled
    gap = shapes["inner-bottom"].distance_to(shapes["inner-top"])
    assert gap == pytest.approx(0, abs=1e-6)


def test_inserts_present_on_both_faces():
    p, ins = CrossRollerBearingParams(), heat_set_insert("M3")
    r = ins.hole_d / 2
    inner = INNER_BOTTOM.build(p)
    assert has_cylinder(OUTER.build(p), r)
    assert has_cylinder(inner, r)
    assert not has_cylinder(OUTER.build(outer_holes=0), r)
    # The inner insert sits wholly in the thickened flange, with its wall above it.
    assert p.inner_flange_t >= ins.depth + ins.wall
    x = p.inner_hole_circle / 2
    assert not inner.is_inside(Vector(x, 0, ins.depth - 0.1))
    assert inner.is_inside(Vector(x, 0, ins.depth + ins.wall - 0.1))


def test_glue_lip_fits_recess_without_interference(assembled):
    """The lip rises above the joint into the top half's recess; they share no volume."""
    p, shapes = assembled
    lip_top = shapes["inner-bottom"].bounding_box().max.Z
    assert lip_top == pytest.approx(p.z_c + LIP_H, abs=1e-3)
    shared = shapes["inner-bottom"] & shapes["inner-top"]
    assert shared.volume == pytest.approx(0, abs=1e-3)


@pytest.mark.parametrize("direction", [1, -1])
def test_races_clear_each_other_at_full_axial_play(assembled, direction):
    """Regression: the first print's flange touched the other race under axial load.

    Push the outer race as far as the rollers allow; a loose fit must remain to both
    inner halves (flange gaps on the flanged bearing, race gap on both).
    """
    p, shapes = assembled
    shifted = Pos(0, 0, direction * p.raceway.max_shift) * shapes["outer"]
    for inner in ("inner-bottom", "inner-top"):
        assert shifted.distance_to(shapes[inner]) >= fit(Fit.LOOSE) - 1e-6


def test_top_half_can_be_sanded_for_preload(assembled):
    """The recess clears the lip even with SAND_ALLOWANCE removed from the joint face."""
    p, shapes = assembled
    lip_zone = Pos(0, 0, p.z_c) * Cylinder(p.od, p.height, align=ABOVE)
    lip = shapes["inner-bottom"] & lip_zone
    sanded = Pos(0, 0, -(SAND_ALLOWANCE - 1e-3)) * shapes["inner-top"]
    assert lip.volume > 0
    assert (sanded & lip).volume == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize(
    "kw",
    [
        {"roller_count": 15},
        {"bore": 30.0},  # inner race wall too thin for 16 rollers
        {"od": 55.0},  # outer race wall too thin
        {"height": 18.0},  # no land left under the flanges
        {"flange_t": 1.0},
        {"inner_hole_circle": 26.0},  # inserts break into the bore
        {"outer_hole_circle": 46.0},  # inserts over the running gap
        {"outer_holes": 40},  # too close together
        {"bore_fit": "tight"},
        {"roller_length": 9.0},
        {"roller_slack": 0.0},
    ],
)
def test_bearing_invalid_params(kw):
    with pytest.raises((ValueError, KeyError)):
        CrossRollerBearingParams(**kw)


# --- plain bearing -----------------------------------------------------------------


def test_plain_defaults_are_round_and_flush():
    p = CrossRollerPlainParams()
    assert (p.od, p.height, p.bore_d) == (60.0, 16.0, pytest.approx(hole_d(25.4, Fit.SNUG)))
    assert_bbox(PLAIN_OUTER.build(p), (p.od, p.od, p.height))


@pytest.mark.parametrize("z", ["bottom", "top"])
def test_plain_bore_and_od_are_chamfered_on_both_faces(z):
    """A point just inside each corner is cut away by the chamfer, kept without it."""
    p = CrossRollerPlainParams()
    zz = 0.1 if z == "bottom" else p.height - 0.1
    c = p.chamfer
    inner = {pl.label: pl.shape for pl in PLAIN.build(p)}
    race = inner["inner-bottom"] if z == "bottom" else inner["inner-top"]
    flat = {pl.label: pl.shape for pl in PLAIN.build(chamfer=0)}
    flat_race = flat["inner-bottom"] if z == "bottom" else flat["inner-top"]
    bore_corner = Vector(p.bore_d / 2 + c / 2, 0, zz)
    od_corner = Vector(p.od / 2 - c / 2, 0, zz)
    assert not race.is_inside(bore_corner) and flat_race.is_inside(bore_corner)
    assert not inner["outer"].is_inside(od_corner) and flat["outer"].is_inside(od_corner)


def test_plain_has_no_mounting_holes():
    r = heat_set_insert("M3").hole_d / 2
    assert not has_cylinder(PLAIN_OUTER.build(), r)
    assert not has_cylinder(PLAIN_INNER_BOTTOM.build(), r)


@pytest.mark.parametrize(
    "kw",
    [
        {"chamfer": -1.0},
        {"chamfer": 8.0},  # would eat the race face
        {"od": 55.0},  # outer race wall too thin for 16 rollers
        {"bore": 30.0},
        {"height": 12.0},  # no land above and below the channel
    ],
)
def test_plain_invalid_params(kw):
    with pytest.raises(ValueError):
        CrossRollerPlainParams(**kw)
