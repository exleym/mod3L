# mod3l

CAD-as-code for 3D printing: parametric parts written in Python with
[build123d](https://build123d.readthedocs.io). They're version-controlled, unit-tested,
auto-exported, and documented. The repo is set up for AI-assisted design with Claude Code.

```bash
make install                      # uv sync + pre-commit hooks
uv run mod3l list                 # registered parts
uv run mod3l check l-bracket      # build + printability report
uv run mod3l render l-bracket     # 6-view PNG → build/renders/
make viewer                       # interactive viewer at http://127.0.0.1:3939/viewer
uv run mod3l show l-bracket       #   …and push a part to it
uv run mod3l export l-bracket -f 3mf
make test                         # fast tests
make serve                        # docs at http://127.0.0.1:8000
```

## Layout

```
src/mod3l/
  core/        registry (@part), printing (printer/fits/screws), checks, features, export, render
  parts/       one module per part: auto-discovered, auto-tested, auto-documented
  testing.py   assertion helpers for part tests
  cli.py       `mod3l` command
  docgen.py    generates docs/parts/*
tests/         contract tests for every part + per-part behaviour tests
docs/          mkdocs-material site (GitHub Pages via .github/workflows/docs.yml)
.claude/       Claude Code rules, skills (/new-part, /review-part), hooks, settings
CLAUDE.md      project memory for Claude
```

See [docs/workflow.md](docs/workflow.md) and [docs/ai-workflow.md](docs/ai-workflow.md).
