# Workflow

```mermaid
flowchart LR
  A[edit part .py] --> B[mod3l check]
  B --> C[mod3l render / show]
  C -->|wrong| A
  C --> D[pytest]
  D -->|red| A
  D --> E[commit / PR]
  E --> F[CI: tests + exports + docs]
  F --> G[mod3l export → slicer]
```

## 1. Design

Parts live in `src/mod3l/parts/`. Each one has a frozen params dataclass and a
`@part`-decorated builder. See [Writing a part](writing-parts.md).

## 2. View

There are two viewers for two different audiences:

**Interactive (for you): OCP CAD Viewer.** It gives orbit, measure, section planes, and a
tree of faces and edges.

- *VS Code (recommended):* the **OCP CAD Viewer** extension docks it next to the code;
  tasks and an F5 debug config push the open part to it. See
  [Editor setup](editor.md).
- *Any browser:* run `make viewer`, which is `uv run python -m ocp_viewer`, then open
  <http://127.0.0.1:3939/viewer>.

Then push a part to it, by name or by module path:

```bash
uv run mod3l show l-bracket -p width=30 -v m4-heavy
uv run mod3l show src/mod3l/parts/spacer.py
```

For exploration, scratch scripts in `scratch/` (gitignored) can call
`ocp_vscode.show()` directly; see [Editor setup](editor.md#scratch-scripts).

**Static (for agents, CI, docs): `mod3l render`.** Writes a six-view PNG (iso, front,
right, top, iso-back, bottom) with mm axes on the orthographic views. It's headless and
deterministic, and it's what Claude reads to check its own work.

## 3. Check & test

```bash
uv run mod3l check l-bracket --all-variants   # valid, manifold, bed fit, overhangs, mass
uv run pytest -n auto -m "not slow"           # fast suite (also run by pre-commit + Claude's Stop hook)
uv run pytest -n auto                         # everything incl. STEP round-trips and param sweeps
```

Every registered part automatically gets the contract tests in `tests/test_all_parts.py`.

## 4. Export

```bash
uv run mod3l export l-bracket              # STEP + STL + 3MF → build/exports/
uv run mod3l export l-bracket -f 3mf -p width=30
uv run mod3l export --all                  # every part × variant
```

Export refuses parts that fail checks. STEP is for other CAD tools (Fusion, FreeCAD,
Onshape); 3MF is preferred over STL for slicers since it carries units.

## 5. Ship

Every change goes through a branch and PR, one part per branch:

| prefix | for | example |
|---|---|---|
| `part/` | a new part, or a real change to one part (new variant, redesign) | `part/tolerance-gauge` |
| `fix/` | wrong geometry, a failed print, or a bug in a part or core | `fix/spacer-nut-trap-depth` |
| `feat/` | tooling and library work: CLI, checks, features, render | `feat/watch` |
| `ci/`, `docs/`, `chore/` | infra, docs only, dependencies and cleanup | `ci/gh-pages-branch` |

The PR template carries the definition of done plus a **Printed?** table. CI can't verify
a real print, so the PR records it next to the geometry that produced it. A part's
PR can stay open through test prints and merge once the physical part is right.

CI runs lint and the full test suite, uploads every export as a build artifact, and
publishes this site, with per-part previews and downloads, to GitHub Pages (from the
`gh-pages` branch, which CI rewrites on every push to `main`).
