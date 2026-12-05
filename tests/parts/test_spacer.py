"""Behavioural tests for the spacer."""

from __future__ import annotations

import math

import pytest

from mod3l.core import get, screw
from mod3l.parts.spacer import SpacerParams
from mod3l.testing import assert_bbox, has_cylinder

SPEC = get("spacer")


def test_size_and_bore():
    shape = SPEC.build(outer_d=9, height=15)
    assert_bbox(shape, (9, 9, 15))
    assert has_cylinder(shape, screw("M3").clearance_d / 2)


def test_volume_matches_analytic_without_chamfer():
    s = screw("M3")
    shape = SPEC.build(outer_d=8, height=10, chamfer=0)
    expected = math.pi * (4**2 - (s.clearance_d / 2) ** 2) * 10
    assert shape.volume == pytest.approx(expected, rel=1e-6)


def test_nut_trap_removes_material():
    base = dict(outer_d=10, height=10)
    assert SPEC.build(nut_trap=True, **base).volume < SPEC.build(nut_trap=False, **base).volume


@pytest.mark.parametrize(
    "bad",
    [
        {"outer_d": 4},
        {"nut_trap": True, "outer_d": 7},
        {"nut_trap": True, "outer_d": 10, "height": 2},
    ],
)
def test_invalid_params_rejected(bad):
    with pytest.raises(ValueError):
        SpacerParams(**bad)
