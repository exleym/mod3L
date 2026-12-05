"""Contract tests run automatically against EVERY registered part × variant.

A new part gets this coverage for free the moment it's registered. Part-specific
behaviour (dimensions follow params, holes are the right size, ...) belongs in
tests/parts/test_<part>.py.
"""

from __future__ import annotations

import dataclasses

import pytest
from build123d import import_step

from mod3l.core import all_parts
from mod3l.core.export import export_part
from mod3l.testing import assert_printable

CASES = [
    pytest.param(spec, vname, params, id=f"{name}[{vname}]")
    for name, spec in all_parts().items()
    for vname, params in spec.all_variants().items()
]


def test_registry_not_empty():
    assert all_parts(), "no parts discovered under mod3l.parts"


@pytest.mark.parametrize("spec", all_parts().values(), ids=list(all_parts()))
def test_spec_metadata(spec):
    assert spec.summary, f"{spec.name}: add a summary"
    assert dataclasses.is_dataclass(spec.params_cls)
    assert spec.params_cls.__dataclass_params__.frozen, "params dataclass must be frozen"
    for f in dataclasses.fields(spec.params_cls):
        assert (
            f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING
        ), f"{spec.name}.{f.name} needs a default"


@pytest.mark.parametrize(("spec", "vname", "params"), CASES)
def test_builds_printable(spec, vname, params):
    shape = spec.build(params)
    report = assert_printable(shape, f"{spec.name}[{vname}]")
    assert abs(report.bbox_min[2]) < 1e-3, "must rest on Z=0 in print orientation"


@pytest.mark.parametrize(("spec", "vname", "params"), CASES)
def test_deterministic(spec, vname, params):
    a, b = spec.build(params), spec.build(params)
    assert abs(a.volume - b.volume) < 1e-6


@pytest.mark.slow
@pytest.mark.parametrize(("spec", "vname", "params"), CASES)
def test_step_roundtrip(spec, vname, params, tmp_path):
    shape = spec.build(params)
    (step, stl) = export_part(shape, "rt", ["step", "stl"], tmp_path)
    assert stl.stat().st_size > 0
    reloaded = import_step(step)
    assert reloaded.volume == pytest.approx(shape.volume, rel=1e-6)
