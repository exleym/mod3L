## What & why

<!-- Part(s) touched and the intent: what it's for, what changed, which params/variants. -->

## Definition of done

<!-- Delete the part-specific lines for tooling/CI/docs-only PRs. -->

- [ ] `uv run mod3l check <part> --all-variants` clean (any warnings explained below)
- [ ] Render inspected (`uv run mod3l render <part>`), and features are where intended
- [ ] Behaviour tests in `tests/parts/test_<part>.py` pin the intent
- [ ] Module docstring states purpose and print orientation
- [ ] Fast suite green and ruff clean (pre-commit / CI)
- [ ] No magic clearances: tolerances come from `core/printing.py`

## Warnings / trade-offs

<!-- Check warnings you're accepting (overhangs, bed fit, thin walls) and why. -->

## Printed?

<!-- Real prints are the one thing CI can't verify. Fill in once printed, or "not yet". -->

| variant / params | printer · material · layer · infill | result |
|---|---|---|
|  |  |  |
