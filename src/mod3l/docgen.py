"""Generate mkdocs pages for every registered part.

Output (all gitignored, regenerated in CI before ``mkdocs build``)::

    docs/parts/index.md            catalogue
    docs/parts/<name>.md           one page per part
    docs/parts/img/<stem>.png      previews
    docs/parts/files/<stem>.<ext>  STEP / STL / 3MF downloads
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import textwrap
from pathlib import Path

from mod3l.core import registry
from mod3l.core.checks import analyze
from mod3l.core.export import FORMATS, export_part
from mod3l.core.render import render_views


def field_docs(cls: type) -> dict[str, str]:
    """Attribute docstrings (string literal right after a field) from a dataclass,
    including fields inherited from dataclass bases (a subclass's docstring wins)."""
    docs: dict[str, str] = {}
    for klass in reversed(cls.__mro__):
        if hasattr(klass, "__dataclass_fields__"):
            docs |= _own_field_docs(klass)
    return docs


def _own_field_docs(cls: type) -> dict[str, str]:
    """Attribute docstrings declared in ``cls``'s own body."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    except (OSError, TypeError):
        return {}
    body = tree.body[0].body if tree.body and isinstance(tree.body[0], ast.ClassDef) else []
    docs: dict[str, str] = {}
    for node, nxt in zip(body, [*body[1:], None], strict=True):
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(nxt, ast.Expr)
            and isinstance(nxt.value, ast.Constant)
            and isinstance(nxt.value.value, str)
        ):
            docs[node.target.id] = " ".join(nxt.value.value.split())
    return docs


def _md_escape(s: object) -> str:
    return str(s).replace("|", "\\|")


def _part_page(spec: registry.PartSpec, out: Path) -> Path:
    img_dir, file_dir = out / "img", out / "files"
    docs = field_docs(spec.params_cls)
    defaults = spec.default_params()

    lines = [f"# {spec.name}", "", spec.summary, ""]
    module_doc = inspect.getdoc(inspect.getmodule(spec.builder)) or ""
    if module_doc:
        lines += [module_doc, ""]
    lines += [f"Source: `{spec.module}`", ""]

    lines += ["## Parameters", "", "| name | default | description |", "|---|---|---|"]
    for f in dataclasses.fields(spec.params_cls):
        default = getattr(defaults, f.name)
        lines.append(f"| `{f.name}` | `{default!r}` | {_md_escape(docs.get(f.name, ''))} |")
    lines.append("")

    for vname, params in spec.all_variants().items():
        stem = spec.name if vname == "default" else f"{spec.name}--{vname}"
        shape = spec.build(params)
        report = analyze(shape, stem)
        render_views(shape, img_dir / f"{stem}.png", title=stem, size_px=1200)
        export_part(shape, stem, FORMATS, file_dir)

        sx, sy, sz = report.bbox_size
        overrides = spec.variants.get(vname, {})
        lines += [f"## Variant: `{vname}`", ""]
        if overrides:
            lines += ["Overrides: " + ", ".join(f"`{k}={v!r}`" for k, v in overrides.items()), ""]
        lines += [
            f"![{stem}](img/{stem}.png)",
            "",
            f"**{sx:.1f} × {sy:.1f} × {sz:.1f} mm** · {report.volume_mm3:,.0f} mm³ · "
            f"~{report.mass_g():.1f} g (solid PLA) · checks: "
            + ("✅ pass" if report.ok else "❌ " + "; ".join(report.errors)),
            "",
        ]
        if report.warnings:
            lines += ['!!! warning "Printability"\n    ' + "\n    ".join(report.warnings), ""]
        lines += [
            "Download: " + " · ".join(f"[{e.upper()}](files/{stem}.{e})" for e in FORMATS),
            "",
        ]

    page = out / f"{spec.name}.md"
    page.write_text("\n".join(lines), encoding="utf-8")
    return page


def generate(docs_dir: Path = Path("docs")) -> list[Path]:
    out = docs_dir / "parts"
    out.mkdir(parents=True, exist_ok=True)
    parts = registry.all_parts()
    written = [_part_page(spec, out) for spec in parts.values()]

    index = ["# Parts catalogue", "", "| part | summary | tags | variants |", "|---|---|---|---|"]
    for name, spec in parts.items():
        index.append(
            f"| [{name}]({name}.md) | {_md_escape(spec.summary)} | {', '.join(spec.tags)} | "
            f"{len(spec.variants) + 1} |"
        )
    (out / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    written.append(out / "index.md")
    return written
