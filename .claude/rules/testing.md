---
paths:
  - "tests/**/*.py"
---

# Testing conventions

- `tests/test_all_parts.py` already asserts, for every registered part × variant: builds,
  valid, manifold, single solid, fits the build volume, rests on Z=0, deterministic, and
  (slow) STEP round-trip. **Don't duplicate those** in per-part tests.
- It also covers every assembly × variant: each distinct component is printable as
  configured, labels are unique, and no two components interfere. Per-assembly tests pin
  placement intent (e.g. the pin sits in the chosen hole) and running clearances.
- Per-part tests (`tests/parts/test_<module>.py`) pin down *intent*:
  - overall size follows params → `assert_bbox(shape, (x, y, z))`
  - features exist with the right size → `has_cylinder(shape, r)`, `cylinder_radii(shape)`
  - analytic volume where cheap to compute (catches silent boolean failures)
  - toggles change geometry in the expected direction (`gussets=True` adds volume)
  - invalid params raise `ValueError` in `__post_init__`
  - mating parts: assert clearance between the two (e.g. pin_d < hole_d by 2×fit)
- Get the spec with `SPEC = get("<part-name>")`; build with `SPEC.build(**overrides)`.
- Helpers live in `mod3l.testing`; add new generic helpers there, not in test files.
- Mark param sweeps and anything >1s as `@pytest.mark.slow` (excluded from the Stop hook
  and pre-commit, included in CI).
- Geometry tolerances: default 1e-3 mm. Use `pytest.approx(rel=1e-6)` for volumes.
