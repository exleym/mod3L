"""Behavioural tests for the l-bracket: geometry follows parameters."""

from __future__ import annotations

import pytest

from mod3l.core import get, screw
from mod3l.parts.l_bracket import LBracketParams
from mod3l.testing import assert_bbox, has_cylinder

SPEC = get("l-bracket")


def test_overall_size_follows_params():
    assert_bbox(SPEC.build(), (40, 20, 30))
    assert_bbox(SPEC.build(leg_x=55, width=30, leg_z=35), (55, 30, 35))


@pytest.mark.parametrize("size", ["M3", "M4"])
def test_clearance_hole_matches_screw(size):
    s = screw(size)
    shape = SPEC.build(screw=size, width=25, thickness=5, leg_x=50, leg_z=40)
    assert has_cylinder(shape, s.clearance_d / 2)


def test_gussets_add_material():
    assert SPEC.build(gussets=True).volume > SPEC.build(gussets=False).volume


def test_fillet_adds_material():
    assert SPEC.build(fillet_r=3).volume > SPEC.build(fillet_r=0).volume


@pytest.mark.parametrize(
    "bad",
    [
        {"thickness": 0.8},
        {"width": 8},
        {"leg_x": 12},
        {"screw": "M99"},
    ],
)
def test_invalid_params_rejected(bad):
    with pytest.raises((ValueError, KeyError)):
        LBracketParams(**bad)


@pytest.mark.slow
@pytest.mark.parametrize("t", [2.0, 3.0, 5.0, 8.0])
@pytest.mark.parametrize("w", [15.0, 20.0, 40.0])
def test_param_sweep_stays_printable(t, w):
    from mod3l.testing import assert_printable

    assert_printable(SPEC.build(thickness=t, width=w, leg_x=60, leg_z=50))
