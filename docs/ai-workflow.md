# Working with Claude

The repo is set up so an AI coding agent can do real design iteration: edit
geometry, *see* the result, check it against printability rules, and prove intent with
tests. That way you review diffs and pictures instead of babysitting.

## The loop

1. **Edit**: Claude changes a part module.
2. **Instant feedback** (PostToolUse hook): the file is formatted and linted, then every part
   and variant in it is built and checked. Errors (invalid, non-manifold, too big for the
   bed) go straight back to Claude; on success it gets sizes and warnings as context.
3. **Look**: `mod3l render` produces a six-view PNG that Claude reads as an image.
   The numbers passing isn't enough on its own; the picture has to match the intent.
4. **Test**: Claude writes behaviour tests that pin down what the part should do.
5. **Gate** (Stop hook): if any Python changed, the fast suite must pass before Claude
   can end its turn.

## Pieces

| file | role |
|---|---|
| `CLAUDE.md` | project memory: commands, layout, the design loop, conventions, definition of done |
| `.claude/rules/build123d.md` | build123d idioms and verified pitfalls (plane normals, alignment defaults, 0.14 API changes) |
| `.claude/rules/fdm-design.md` | FDM rules: walls, overhangs, teardrops, hardware, orientation vs load |
| `.claude/rules/testing.md` | what to test per part, and what the contract tests already cover |
| `.claude/skills/new-part` | `/new-part <description>`: requirements → plan → build → render → tests |
| `.claude/skills/review-part` | `/review-part <name>`: check, render, stress params, FDM review |
| `.claude/hooks/post_edit.py` | format/lint, plus geometry check of edited part modules |
| `.claude/hooks/guard_paths.py` | blocks edits to generated files (`build/`, `docs/parts/`, `uv.lock`) |
| `.claude/hooks/stop_gate.py` | fast test suite before finishing (loop-safe) |
| `.claude/hooks/session_start.sh` | puts the part list and git status in context |
| `.claude/settings.json` | the hook wiring, plus pre-approved safe commands (`uv run mod3l/pytest/ruff`) |

Rules files are scoped with `paths:` front-matter, so they load only when Claude works on
matching files.

## Tips

- Give **measurements**, not vibes: "clip for a 6.2 mm cable, M3 screw, 2 mm wall".
  Calipers beat guesses.
- Ask for **variants** up front if you'll want several sizes.
- Iterate on the render: "the gusset should stop 2 mm short of the hole" is precise
  enough for Claude to act on.
- Use `uv run mod3l show <part>` yourself for anything 3D-subtle (fits, interference,
  section views).
