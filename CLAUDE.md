# mod3l — CAD-as-code

Parametric, tested, version-controlled 3D-printable parts written in Python with
[build123d](https://build123d.readthedocs.io) (OCCT kernel). Treat parts like
production code: small reviewed diffs, tests, CI, docs.

## Commands (always via `uv run`; never pip)

| task | command |
|---|---|
| list parts | `uv run mod3l list` |
| *(any `<part>` arg may also be the part module's path, e.g. `src/mod3l/parts/spacer.py`)* | |
| build + printability report | `uv run mod3l check <part> [-v variant] [-p key=val ...] [--all-variants] [--json]` |
| **render PNG to look at** | `uv run mod3l render <part> [-v ...] [-p ...]` → `build/renders/<stem>.png` |
| push to interactive viewer | `uv run mod3l show <part>` (needs VS Code OCP CAD Viewer or `make viewer`) |
| multi-part designs | `<part>` may be an **assembly** for `check` (BOM + interference), `render [--section]`, `show` |
| export STEP/STL/3MF | `uv run mod3l export <part> [-f stl]` / `--all` → `build/exports/` |
| fast tests | `uv run pytest -n auto -m "not slow"` |
| all tests | `uv run pytest -n auto` |
| lint/format | `uv run ruff check --fix . && uv run ruff format .` |
| docs | `uv run mod3l docs && uv run mkdocs serve` |

## Layout

- `src/mod3l/core/` — shared library: `registry` (`@part`), `assembly` (`@assembly`:
  registered parts placed together), `printing` (printer profile,
  fits, screw table), `checks` (validity/manifold/bed-fit/overhang), `features`
  (teardrop, hex pocket…), `export`, `render`.
- `src/mod3l/parts/<name>.py` — one module per part (or family). Auto-discovered.
- `src/mod3l/testing.py` — assertion helpers for part tests.
- `tests/test_all_parts.py` — contract tests applied to **every** part × variant (and assembly ×
  variant: printable components, no interference) automatically.
- `tests/parts/test_<name>.py` — behaviour tests for one part.
- `build/`, `site/`, `docs/parts/` — generated, gitignored. Never edit (a hook blocks it).

## The design loop (follow it for every geometry change)

1. **Edit** the part module. The PostToolUse hook formats it and builds + checks every
   variant it registers; read its report (sizes, errors, warnings) before moving on.
2. **Look**: `uv run mod3l render <part>` then Read the PNG. Six views: iso, front(-Y),
   right(+X), top(+Z), iso back, bottom(-Z); ortho views have mm axes. Verify features are
   where you intended — numbers passing is not the same as the shape being right.
3. **Test**: add/adjust `tests/parts/test_<part>.py` so the intent is pinned down
   (dimensions follow params, holes are the right size, invalid params raise).
4. The Stop hook runs the fast suite; it must be green before you finish.
5. Tell the user what changed and suggest `uv run mod3l show <part>` for them to inspect.

## Part conventions (non-negotiable)

- **Units: mm.** Angles in degrees.
- **Print orientation:** model the part as it sits on the bed — Z up, resting on Z=0.
  Horizontal-axis holes use `features.teardrop`; avoid >45° overhangs.
- **Params:** a `@dataclass(frozen=True)` with a default for every field and an attribute
  docstring (string literal under the field) — docs are generated from these.
  Validate in `__post_init__` (raise `ValueError` with a useful message).
- **Builder:** `@part(name, Params, summary=..., tags=..., variants={...})` on a function
  `(p: Params) -> Part`. Return a `Part` (`builder.part` in builder mode). Pure function:
  no I/O, no `show()`, no globals.
- **No magic clearances.** Use `printing.fit()/hole_d()/pin_d()/screw()` and
  `PRINTER.min_wall`. If a number is a tolerance, it belongs in `core/printing.py`.
- Add useful **variants** (real configurations someone would print); they are tested,
  rendered into the docs and exported by `--all`.
- Shared geometry (a feature used by 2+ parts) goes in `core/features.py` with a unit test.

## Definition of done for a part

`mod3l check <part> --all-variants` clean (no errors; warnings understood/explained) ·
render inspected · behaviour tests written · fast suite green · ruff clean ·
module docstring states purpose + print orientation.

## Git

Never commit to `main`; branch, push, open a PR (fill in `.github/pull_request_template.md`).
The user reviews and merges — never merge yourself. One part per branch.

| prefix | for | example |
|---|---|---|
| `part/` | new part, or substantive change to one part (variant, redesign) | `part/tolerance-gauge` |
| `fix/` | wrong geometry / failed print / bug in a part or core | `fix/spacer-nut-trap-depth` |
| `feat/` | tooling & library: CLI, checks, features, render | `feat/watch` |
| `ci/` `docs/` `chore/` | infra · docs only · deps & cleanup | `ci/gh-pages-branch` |

Branch names use the registered part name (kebab-case). Keep a part's PR open through test
prints when useful; record print results in the PR's "Printed?" table.

## Working with the user

The user is a professional Python developer (ex-quant) and maker with Fusion 360/FreeCAD
background. Be direct; explain build123d-specific idioms when they differ from
Fusion/FreeCAD mental models (e.g. "this is like a sketch-on-face + extrude-cut").
Ask before changing `core/printing.py` calibration numbers — they come from real prints.
