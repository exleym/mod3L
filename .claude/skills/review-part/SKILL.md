---
name: review-part
description: Review an existing mod3l part for correctness, printability, robustness across parameters, and code quality. Use when the user asks to review, audit, or sanity-check a part before printing.
---

# Part review

Argument: part name (see `uv run mod3l list`). If omitted, review parts changed in `git diff`.

1. **Read** the module and its tests.
2. **Check:** `uv run mod3l check <name> --all-variants`. Every warning needs an explanation
   or a fix (overhang → chamfer/teardrop? floating? multi-solid?).
3. **Look:** `uv run mod3l render <name>` (+ each variant) and Read the PNGs. Compare the
   picture to the docstring's stated intent.
4. **Stress parameters:** try edge values via `-p` (min/max plausible sizes, other screw
   sizes, toggles off). Anything that builds but is wrong, or crashes instead of raising a
   clean `ValueError`, is a finding. Suggest the `__post_init__` guard or a slow sweep test.
5. **FDM rules** (`.claude/rules/fdm-design.md`): walls, overhangs, horizontal holes,
   load vs layer direction, bed-contact chamfer, clearances via `core.printing`.
6. **Code:** magic numbers, selectors that depend on list order, duplicated geometry that
   should move to `core/features.py`, missing param docstrings.
7. **Report** findings ranked by impact on the physical print (would fail / would be weak /
   cosmetic / code quality), each with a concrete fix. Ask before applying changes.
