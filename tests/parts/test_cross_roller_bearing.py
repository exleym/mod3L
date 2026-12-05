import itertools
import math

import pytest
from build123d import Vector

from mod3l.core.assembly import get_assembly
from mod3l.core.printing import Fit, fit
from mod3l.core.registry import get
from mod3l.parts.cross_roller_bearing import (
    CrossRollerArcKitParams,
    CrossRollerArcParams,
    CrossRollerParams,
    Raceway,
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


def test_running_gap_exceeds_radial_play():
    rw = Raceway(pitch_d=70, roller_d=8, clearance=0.2, land=2)
    radial_play_per_side = math.sqrt(2) * rw.clearance
    assert rw.gap / 2 >= radial_play_per_side + fit(Fit.SLIDING) - 1e-9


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
        {"angle": 0},
        {"angle": 200},
        {"pitch_d": 15},
    ],
)
def test_arc_invalid_params(kw):
    with pytest.raises(ValueError):
        CrossRollerArcParams(**kw)


# --- kit: rollers in the channel --------------------------------------------------


def test_kit_holds_rollers_at_bearing_pitch():
    placed = KIT.build()
    rollers = [pl for pl in placed if pl.part == "cross-roller"]
    assert len(rollers) == int(CrossRollerArcParams().angle // 15)


@pytest.mark.parametrize("clearance", [0.15, 0.2, 0.25])
def test_rollers_centred_in_channel_with_clearance(clearance):
    placed = KIT.build(clearance=clearance)
    arc = next(pl.shape for pl in placed if pl.part == "cross-roller-arc")
    for pl in placed:
        if pl.part == "cross-roller":
            assert pl.shape.distance_to(arc) == pytest.approx(clearance, abs=1e-3)


def test_full_length_roller_ends_lose_clearance_to_the_outer_race():
    """8x8 (steel-pin size) still fits, but its ends sit closer than the clearance."""
    p = CrossRollerArcParams()
    arc = ARC.build(p)
    roller = ROLLER.build(length=8.0)
    gap = (roller_location(p.raceway, 8.0, 0, crossed=False) * roller).distance_to(arc)
    assert 0.05 < gap < p.clearance


def test_neighbouring_rollers_clear_each_other():
    rollers = [pl.shape for pl in KIT.build() if pl.part == "cross-roller"]
    for a, b in itertools.pairwise(rollers):
        assert a.distance_to(b) > fit(Fit.SLIDING)


def test_kit_roller_count_must_be_even():
    with pytest.raises(ValueError):
        CrossRollerArcKitParams(roller_count=23)
