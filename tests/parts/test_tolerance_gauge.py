"""Behaviour tests for the tolerance gauge plate and its reference pin."""

from __future__ import annotations

import math

import pytest

from mod3l.core.registry import get
from mod3l.parts.tolerance_gauge import (
    CORNER_R,
    ENGRAVE_DEPTH,
    LABEL_GAP,
    LABEL_H,
    ToleranceGaugeParams,
    ToleranceGaugePinParams,
    _label,
    clearance_label,
    pitch,
)
from mod3l.testing import assert_bbox, cylinder_radii

GAUGE = get("tolerance-gauge")
PIN = get("tolerance-gauge-pin")


# --- clearance schedule -------------------------------------------------------------


def test_clearances_follow_start_step_count():
    p = ToleranceGaugeParams(start=0.05, step=0.1, count=4)
    assert p.clearances == pytest.approx((0.05, 0.15, 0.25, 0.35))
    assert p.hole_diameters == pytest.approx(tuple(p.nominal_d + 2 * c for c in p.clearances))


def test_default_range_spans_the_fit_classes():
    # Default plate must bracket PRESS..LOOSE from core/printing so one print calibrates all.
    from mod3l.core.printing import CLEARANCE

    p = ToleranceGaugeParams()
    assert min(p.clearances) <= min(CLEARANCE.values())
    assert max(p.clearances) >= max(CLEARANCE.values())


@pytest.mark.parametrize(
    ("clearance", "label"),
    [(0.0, "0"), (0.15, "15"), (0.1 + 0.05, "15"), (0.025, "2.5"), (-0.05, "-5"), (-0.0, "0")],
)
def test_clearance_label_is_hundredths_of_a_mm(clearance, label):
    assert clearance_label(clearance) == label


def test_default_labels():
    assert ToleranceGaugeParams().labels_text == ("0", "5", "10", "15", "20", "25", "30", "35")


# --- plate geometry -----------------------------------------------------------------


def _plain(**kw):
    """Plate without labels: exact, font-independent geometry."""
    return GAUGE.build(labels=False, **kw)


@pytest.mark.parametrize("kw", [{}, {"count": 5, "step": 0.1}, {"nominal_d": 3.0, "start": 0.1}])
def test_one_hole_per_clearance_at_the_right_size(kw):
    p = ToleranceGaugeParams(labels=False, **kw)
    expected = sorted({round(d / 2, 3) for d in p.hole_diameters} | {CORNER_R})
    assert cylinder_radii(_plain(**kw)) == expected


@pytest.mark.parametrize("count", [3, 8, 12])
def test_bbox_follows_count_and_hole_size(count):
    p = ToleranceGaugeParams(count=count, labels=False)
    max_d = max(p.hole_diameters)
    assert_bbox(_plain(count=count), (count * p.min_pitch + p.web, max_d + 2 * p.web, p.thickness))


def test_volume_is_plate_minus_chamfered_holes():
    # Analytic check catches silently failed booleans (e.g. a hole that didn't cut).
    p = ToleranceGaugeParams(labels=False)
    length = p.count * p.min_pitch + p.web
    width = max(p.hole_diameters) + 2 * p.web
    plate = (length * width - (4 - math.pi) * CORNER_R**2) * p.thickness
    c, t = p.chamfer, p.thickness

    def hole(d):
        r, big = d / 2, d / 2 + p.chamfer
        frustum = math.pi * c / 3 * (big**2 + big * r + r**2)
        return math.pi * r**2 * (t - 2 * c) + 2 * frustum

    expected = plate - sum(hole(d) for d in p.hole_diameters)
    assert GAUGE.build(p).volume == pytest.approx(expected, rel=1e-6)


def test_chamfer_zero_gives_plain_cylinders():
    a, b = _plain(chamfer=0.0), _plain()
    assert a.volume > b.volume  # chamfers remove material


def test_labels_are_engraved_into_the_top():
    p = ToleranceGaugeParams()
    plain, labelled = _plain(), GAUGE.build()
    pb, lb = plain.bounding_box().size, labelled.bounding_box().size
    assert pytest.approx(pb.X) == lb.X  # default labels fit the hole pitch
    assert pytest.approx(p.thickness) == lb.Z  # engraved, not embossed
    band = lb.Y - pb.Y
    assert band == pytest.approx(LABEL_GAP + LABEL_H)
    unengraved = plain.volume + band * pb.X * p.thickness
    engraved = unengraved - labelled.volume
    # Something was cut, and no more than a label-band-deep slab of ENGRAVE_DEPTH.
    assert 0 < engraved < band * pb.X * ENGRAVE_DEPTH


def test_pitch_widens_so_labels_never_touch():
    fine = GAUGE.make_params({"step": 0.025, "count": 10})
    widest = max(_label(t).bounding_box().size.X for t in fine.labels_text)
    assert pitch(fine) >= widest + LABEL_GAP - 1e-9
    assert pitch(fine) > fine.min_pitch  # "12.5" is wider than the holes need
    assert pitch(ToleranceGaugeParams(labels=False)) == ToleranceGaugeParams().min_pitch


@pytest.mark.parametrize(
    "kw",
    [
        {"count": 1},
        {"count": 2.5},
        {"step": 0.0},
        {"step": -0.05},
        {"nominal_d": 0.0},
        {"start": -2.3},  # smallest hole below min_wall
        {"web": 0.5},
        {"chamfer": -0.1},
        {"chamfer": 2.0},  # >= half the plate thickness
        {"thickness": 0.9},
    ],
)
def test_invalid_gauge_params_raise(kw):
    with pytest.raises(ValueError):
        ToleranceGaugeParams(**kw)


# --- pin + mating -------------------------------------------------------------------


def test_pin_size_follows_params():
    p = ToleranceGaugePinParams(nominal_d=4.0, length=8.0, tab_t=3.0)
    shape = PIN.build(p)
    assert_bbox(shape, (*p.tab_size, p.tab_t + p.length))
    assert 2.0 in cylinder_radii(shape)


def test_pin_matches_plate_and_clearances_are_exact():
    # The whole point: hole_i - pin == 2 * clearance_i, per side == clearance_i.
    plate, pin = ToleranceGaugeParams(), ToleranceGaugePinParams()
    assert pin.nominal_d == plate.nominal_d
    for d, c in zip(plate.hole_diameters, plate.clearances, strict=True):
        assert (d - pin.nominal_d) / 2 == pytest.approx(c)
    # The pin is long enough to pass through the plate past its own chamfer and fillet.
    assert pin.length - pin.chamfer - pin.root_fillet > plate.thickness


def test_variants_pair_up():
    assert GAUGE.variants["m3"]["nominal_d"] == PIN.variants["m3"]["nominal_d"]


@pytest.mark.parametrize(
    "kw",
    [{"nominal_d": 1.0}, {"tab_t": 0.2}, {"chamfer": 2.0}, {"root_fillet": -1}, {"length": 1.0}],
)
def test_invalid_pin_params_raise(kw):
    with pytest.raises(ValueError):
        ToleranceGaugePinParams(**kw)


# --- kit assembly -------------------------------------------------------------------


def _kit():
    from mod3l.core.assembly import get_assembly

    return get_assembly("tolerance-gauge-kit")


@pytest.mark.parametrize("hole", [0, 4, 7])
def test_kit_seats_pin_in_the_chosen_hole(hole):
    from mod3l.parts.tolerance_gauge import hole_positions

    plate_p, pin_p = ToleranceGaugeParams(), ToleranceGaugePinParams()
    plate, pin = _kit().build(hole=hole)
    pin_axis_x = pin.shape.bounding_box().center().X
    assert pin_axis_x == pytest.approx(hole_positions(plate_p)[hole])
    # Plate sits on the pin's straight section: above the root fillet, below the tip chamfer.
    z0, z1 = plate.shape.bounding_box().min.Z, plate.shape.bounding_box().max.Z
    assert z0 >= pin_p.tab_t + pin_p.root_fillet
    assert z1 <= pin_p.tab_t + pin_p.length - pin_p.chamfer


def test_kit_invalid_hole_raises():
    from mod3l.parts.tolerance_gauge import ToleranceGaugeKitParams

    with pytest.raises(ValueError):
        ToleranceGaugeKitParams(hole=8)
    with pytest.raises(ValueError):
        ToleranceGaugeKitParams(hole=-1)
