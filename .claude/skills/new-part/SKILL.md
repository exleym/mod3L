---
name: new-part
description: Scaffold and design a new parametric printable part in mod3l — requirements, params dataclass, builder, variants, render-inspect loop, tests. Use when the user asks to design/create/model a new part.
---

# New part workflow

Argument (optional): a short description of the part, e.g. `/new-part cable clip for 6mm cable`.

## 1. Requirements (ask only what you can't reasonably default)
Pin down: function / what it attaches to; critical dimensions (and which are measured
from real objects — ask for measurements, don't guess); hardware (screw size, inserts);
load direction (drives print orientation); anything it must mate with.
State your assumptions in one short list and proceed unless something is truly blocking.

## 2. Plan
- Name: kebab-case part name, snake_case module `src/mod3l/parts/<module>.py`.
- Print orientation and why (load vs layer direction, overhangs, bed contact).
- Parameter list with defaults + which are derived (don't make derived values params).
- Feature sequence in Fusion terms (sketch → extrude → cut → fillet) mapped to build123d.
- 1–3 meaningful variants.

## 3. Implement (use an existing part as template)
`src/mod3l/parts/l_bracket.py` (builder mode) or `spacer.py` (algebra mode). Required:
module docstring (purpose + print orientation) · frozen params dataclass with attribute
docstrings + `__post_init__` validation · `@part(...)` builder returning `Part` ·
clearances from `mod3l.core.printing`. The post-edit hook reports build/check results.

## 4. Look at it
`uv run mod3l render <name>` and `--variant` for each variant → Read each PNG. Check each
view against intent: features present, positioned right, oriented right (teardrops
point +Z, part sits on Z=0), nothing floating or severed. Iterate until right.

## 5. Tests
`tests/parts/test_<module>.py` per `.claude/rules/testing.md` (bbox follows params,
key features sized right, toggles behave, invalid params raise).

## 6. Wrap up
Run `uv run mod3l check <name> --all-variants` and the fast suite. Report to the user:
summary, params table, render path, warnings + how to print (orientation, supports?,
suggested walls/infill), and `uv run mod3l show <name>` to inspect interactively.
Offer `uv run mod3l export <name> -f 3mf` when they're ready to slice.
