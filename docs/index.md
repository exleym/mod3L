# mod3l

**CAD-as-code for 3D printing.** Every part here is a Python function written with
[build123d](https://build123d.readthedocs.io): parametric, version-controlled in git,
reviewed like code, unit-tested, and exported automatically.

<div class="grid cards" markdown>

- **[Parts catalogue](parts/index.md)**: previews, parameters and STEP / STL / 3MF downloads for every part and variant.
- **[Workflow](workflow.md)**: design → view → test → export, and the tools behind each step.
- **[Working with Claude](ai-workflow.md)**: how the AI-assisted design loop is wired up (hooks, rules, skills).
- **[Printing & calibration](printing.md)**: tune clearances to *your* printer once and every part inherits them.

</div>

## Quick start

```bash
uv sync                          # install (Python 3.13, build123d, dev tools)
uv run mod3l list                # what's here
uv run mod3l check l-bracket     # build + printability report
uv run mod3l render l-bracket    # build/renders/l-bracket.png
uv run mod3l export l-bracket -f 3mf
```

## Why code instead of Fusion / FreeCAD?

| | GUI CAD | mod3l |
|---|---|---|
| History | opaque binary file, timeline | readable git diffs, branches, PRs |
| Parameters | user parameters table | typed dataclass, validated, documented |
| Variants | copy the file | `variants={...}`, tested + exported in CI |
| "Does it still work?" | open it and look | `pytest`: valid, manifold, fits bed, dims follow params |
| AI assistance | limited | an agent edits code, renders, *looks*, tests, iterates |
