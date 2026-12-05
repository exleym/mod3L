"""Assertion helpers for part tests. Import in tests: ``from mod3l.testing import *``."""

from __future__ import annotations

from collections.abc import Sequence

from build123d import GeomType, Part

from mod3l.core.checks import PartReport, analyze

__all__ = ["approx_eq", "assert_bbox", "assert_printable", "cylinder_radii", "has_cylinder"]

TOL = 1e-3


def approx_eq(a: float, b: float, tol: float = TOL) -> bool:
    return abs(a - b) <= tol


def assert_bbox(shape: Part, size: Sequence[float], tol: float = TOL) -> None:
    """Assert bounding-box size (X, Y, Z) in mm."""
    bb = shape.bounding_box().size
    actual = (bb.X, bb.Y, bb.Z)
    assert all(approx_eq(a, e, tol) for a, e in zip(actual, size, strict=True)), (
        f"bbox {tuple(round(a, 4) for a in actual)} != expected {tuple(size)}"
    )


def assert_printable(shape: Part, name: str = "part", *, single_solid: bool = True) -> PartReport:
    """Assert no check errors (valid, manifold, fits printer) and optionally one solid."""
    report = analyze(shape, name)
    assert report.ok, report.summary()
    if single_solid:
        assert report.n_solids == 1, f"expected 1 solid, got {report.n_solids}"
    return report


def cylinder_radii(shape: Part) -> list[float]:
    """Sorted unique radii of all cylindrical faces (holes and bosses), rounded to 1µm."""
    radii = {round(f.radius, 3) for f in shape.faces().filter_by(GeomType.CYLINDER)}
    return sorted(radii)


def has_cylinder(shape: Part, radius: float, tol: float = TOL) -> bool:
    return any(approx_eq(r, radius, tol) for r in cylinder_radii(shape))
