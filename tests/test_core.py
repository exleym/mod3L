"""Unit tests for the core library: registry, printing rules, checks, features."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from build123d import Align, Box, Cylinder, Pos, extrude

from mod3l.core import Fit, fit, hole_d, pin_d, screw
from mod3l.core.checks import analyze
from mod3l.core.features import hex_pocket, teardrop
from mod3l.core.printing import Printer
from mod3l.core.registry import PartSpec, _coerce, part

UP = (Align.CENTER, Align.CENTER, Align.MIN)


# ------------------------------------------------------------------ registry
@dataclass(frozen=True)
class _P:
    size: float = 10.0
    count: int = 2
    hollow: bool = False
    label: str = "x"


def _spec() -> PartSpec:
    return PartSpec("t", _P, lambda p: Box(p.size, p.size, p.size, align=UP))


def test_make_params_coerces_cli_strings():
    p = _spec().make_params({"size": "12.5", "count": "3", "hollow": "true", "label": "y"})
    assert p == _P(12.5, 3, True, "y")


def test_make_params_rejects_unknown():
    with pytest.raises(KeyError, match="Unknown parameter"):
        _spec().make_params({"nope": 1})


@pytest.mark.parametrize(
    ("raw", "typ", "out"), [("0", bool, False), ("yes", bool, True), (5, int, 5)]
)
def test_coerce(raw, typ, out):
    assert _coerce(raw, typ) == out


def test_build_rejects_non_part():
    bad = PartSpec("bad", _P, lambda p: 42)
    with pytest.raises(TypeError, match=r"expected build123d\.Part"):
        bad.build()


def test_all_variants_includes_default():
    spec = PartSpec("t", _P, lambda p: None, variants={"big": {"size": 20}})
    assert spec.all_variants() == {"default": _P(), "big": _P(size=20)}


def test_part_decorator_requires_dataclass():
    with pytest.raises(TypeError):
        part("x", int)


# ------------------------------------------------------------------ printing
def test_fit_ordering():
    assert fit(Fit.PRESS) < fit(Fit.SNUG) < fit(Fit.SLIDING) < fit(Fit.LOOSE)


def test_hole_and_pin_are_symmetric():
    assert hole_d(5, "sliding") - 5 == pytest.approx(5 - pin_d(5, "sliding"))
    assert hole_d(5, Fit.LOOSE) == pytest.approx(5 + 2 * fit("loose"))


def test_screw_table_sane():
    m3 = screw("M3")
    assert m3.tap_d < m3.d < m3.clearance_d < m3.head_d
    with pytest.raises(KeyError):
        screw("M99")


# ------------------------------------------------------------------ checks
def test_analyze_box():
    r = analyze(Box(10, 20, 30, align=UP), "box")
    assert r.ok and r.valid and r.manifold and r.n_solids == 1
    assert r.volume_mm3 == pytest.approx(6000)
    assert r.bbox_size == pytest.approx((10, 20, 30))
    assert r.overhang_area_mm2 == pytest.approx(0, abs=1e-6)
    assert not r.warnings


def test_analyze_flags_too_big():
    tiny = Printer("tiny", (50, 50, 50))
    r = analyze(Box(60, 10, 10, align=UP), "big", printer=tiny)
    assert not r.ok and any("build volume" in e for e in r.errors)


def test_analyze_warns_off_bed_and_multi_solid():
    two = Box(5, 5, 5, align=UP) + Pos(20, 0, 3) * Box(5, 5, 5, align=UP)
    r = analyze(two, "two")
    assert r.ok
    assert any("separate solids" in w for w in r.warnings)
    assert analyze(Pos(0, 0, 1) * Box(5, 5, 5), "float").warnings


def test_overhang_detects_t_shape():
    # 20x20 cap on a 5x5 post: cap underside minus post footprint is overhang.
    t = Box(5, 5, 10, align=UP) + Pos(0, 0, 10) * Box(20, 20, 2, align=UP)
    assert analyze(t, "t").overhang_area_mm2 == pytest.approx(400 - 25, rel=1e-3)


# ------------------------------------------------------------------ features
def test_teardrop_area_bigger_than_circle_and_points_up():
    import math

    r = 2.0
    td = teardrop(r)
    assert td.area > math.pi * r**2
    bb = td.bounding_box()
    assert pytest.approx(r * math.sqrt(2)) == bb.max.Y
    assert pytest.approx(-r) == bb.min.Y


def test_hex_pocket_across_flats():
    hp = hex_pocket(5.5)
    assert pytest.approx(5.5) == hp.bounding_box().size.Y


def test_features_extrude_to_valid_solids():
    for sk in (teardrop(1.5), hex_pocket(5.5)):
        assert extrude(sk, 3).is_valid
    assert Cylinder(1, 1).is_valid


def test_get_by_module_path(monkeypatch):
    from pathlib import Path

    import mod3l.parts
    from mod3l.core.registry import get

    parts_dir = Path(mod3l.parts.__path__[0])
    assert get(str(parts_dir / "spacer.py")).name == "spacer"
    monkeypatch.chdir(parts_dir.parent.parent.parent)  # repo root: relative paths work too
    assert get("src/mod3l/parts/l_bracket.py").name == "l-bracket"
    with pytest.raises(KeyError, match="registers 0 parts"):
        get(str(parts_dir / "__init__.py"))
    with pytest.raises(KeyError, match="not a part module"):
        get(__file__)
