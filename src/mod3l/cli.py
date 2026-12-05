"""``mod3l`` command-line interface.

mod3l list                          # registered parts + assemblies
mod3l check l-bracket -p width=30   # build + printability report
mod3l check tolerance-gauge-kit     # assembly: BOM + per-part checks + interference
mod3l render l-bracket              # multi-view PNG → build/renders/
mod3l render tolerance-gauge-kit --section   # half cut-away, coloured by part
mod3l show l-bracket                # push to OCP CAD Viewer (VS Code or standalone)
mod3l export l-bracket -f stl       # → build/exports/
mod3l export --all                  # every part × every variant
mod3l docs                          # generate docs/parts/* (used by CI)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from mod3l.core import registry
from mod3l.core.assembly import AssemblySpec, Placed, all_assemblies, bom, lookup
from mod3l.core.checks import analyze, interferences
from mod3l.core.export import EXPORT_DIR, FORMATS, export_part

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)

PartArg = Annotated[
    str, typer.Argument(help="Part name (see `mod3l list`) or path to its module .py file.")
]
AnyArg = Annotated[
    str,
    typer.Argument(help="Part or assembly name (see `mod3l list`), or a part module's path."),
]
ParamOpt = Annotated[
    list[str] | None,
    typer.Option("--param", "-p", help="Override a parameter: -p width=30 (repeatable)."),
]
VariantOpt = Annotated[
    str | None, typer.Option("--variant", "-v", help="Start from a named variant.")
]


def _spec(name: str) -> registry.PartSpec:
    """Resolve a part name or module path; unknown parts are a usage error, not a crash."""
    try:
        return registry.get(name)
    except KeyError as e:
        raise typer.BadParameter(e.args[0], param_hint="NAME") from None


def _lookup(name: str) -> registry.PartSpec | AssemblySpec:
    """Like :func:`_spec`, but assemblies are accepted too."""
    try:
        return lookup(name)
    except KeyError as e:
        raise typer.BadParameter(e.args[0], param_hint="NAME") from None


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


def _scene(spec, params, stem: str):
    """(labels, shapes, colours) to render or show; assemblies are coloured by part."""
    from mod3l.core.render import PALETTE

    if isinstance(spec, AssemblySpec):
        placed = spec.build(params)
        order = list(dict.fromkeys(pl.part for pl in placed))
        colours = [PALETTE[order.index(pl.part) % len(PALETTE)] for pl in placed]
        return [pl.label for pl in placed], [pl.shape for pl in placed], colours
    return [stem], [spec.build(params)], [PALETTE[0]]


def _params(spec: registry.Spec, variant: str | None, overrides: list[str] | None):
    base = dict(spec.variants.get(variant, {})) if variant and variant != "default" else {}
    if variant and variant != "default" and variant not in spec.variants:
        raise typer.BadParameter(f"{spec.name} has no variant {variant!r}: {list(spec.variants)}")
    for item in overrides or []:
        key, sep, value = item.partition("=")
        if not sep:
            raise typer.BadParameter(f"--param expects key=value, got {item!r}")
        base[key.strip()] = value.strip()
    return spec.make_params(base)


def _stem(name: str, variant: str | None, overrides: list[str] | None) -> str:
    stem = name if not variant or variant == "default" else f"{name}--{variant}"
    return f"{stem}--custom" if overrides else stem


@app.command("list")
def list_parts(as_json: Annotated[bool, typer.Option("--json")] = False) -> None:
    """List registered parts, then assemblies."""
    parts, assemblies = registry.all_parts(), all_assemblies()
    if as_json:
        out = {n: {"summary": s.summary, "variants": list(s.variants), "module": s.module}
               for n, s in parts.items()}  # fmt: skip
        if assemblies:
            out["_assemblies"] = {
                n: {"summary": s.summary, "variants": list(s.variants), "module": s.module}
                for n, s in assemblies.items()
            }
        typer.echo(json.dumps(out, indent=2))
        return
    for name, spec in parts.items():
        variants = f"  variants: {', '.join(spec.variants)}" if spec.variants else ""
        typer.echo(f"{name:24s} {spec.summary}{variants}")
    if assemblies:
        typer.echo("\nassemblies:")
        for name, spec in assemblies.items():
            variants = f"  variants: {', '.join(spec.variants)}" if spec.variants else ""
            typer.echo(f"{name:24s} {spec.summary}{variants}")


@app.command()
def check(
    name: AnyArg,
    param: ParamOpt = None,
    variant: VariantOpt = None,
    all_variants: Annotated[bool, typer.Option("--all-variants", "-a")] = False,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Build a part and report validity, size, mass, and printability. Exit 1 on errors.

    For an assembly: bill of materials, the checks for every distinct component, and
    interference between components.
    """
    spec = _lookup(name)
    name = spec.name
    if all_variants:
        targets = {f"{name}[{v}]": p for v, p in spec.all_variants().items()}
    else:
        targets = {f"{name}[{variant or 'default'}]": _params(spec, variant, param)}
    if isinstance(spec, AssemblySpec):
        _check_assembly(spec, targets, as_json)
        return
    reports = [analyze(spec.build(p), label) for label, p in targets.items()]
    if as_json:
        typer.echo(json.dumps([r.to_dict() for r in reports], indent=2))
    else:
        typer.echo("\n\n".join(r.summary() for r in reports))
    if not all(r.ok for r in reports):
        raise typer.Exit(1)


def _check_assembly(spec: AssemblySpec, targets: dict, as_json: bool) -> None:
    results, ok = [], True
    for label, params in targets.items():
        placed: list[Placed] = spec.build(params)
        counts = bom(placed)
        reports = [analyze(registry.get(part).build(p), part) for part, p in counts]
        clashes = interferences([(pl.label, pl.shape) for pl in placed])
        ok &= all(r.ok for r in reports) and not clashes
        results.append((label, counts, reports, clashes))
    if as_json:
        typer.echo(json.dumps([{
            "name": label, "ok": all(r.ok for r in reports) and not clashes,
            "bom": [{"part": part, "qty": n} for (part, _), n in counts.items()],
            "parts": [r.to_dict() for r in reports],
            "interferences": [vars(c) for c in clashes],
        } for label, counts, reports, clashes in results], indent=2))  # fmt: skip
    else:
        for label, counts, reports, clashes in results:
            status = "OK" if all(r.ok for r in reports) and not clashes else "FAIL"
            typer.echo(f"[{status}] {label}  ({sum(counts.values())} components)")
            for ((part, _), n), r in zip(counts.items(), reports, strict=True):
                size = " x ".join(f"{v:.1f}" for v in r.bbox_size)
                flag = "" if r.ok else "  <-- " + "; ".join(r.errors)
                typer.echo(f"  {n:3d} × {part:28s} {size} mm{flag}")
                for w in r.warnings:
                    typer.echo(f"        warning: {w}")
            for c in clashes:
                typer.echo(f"  INTERFERENCE {c}")
            typer.echo("")
    if not ok:
        raise typer.Exit(1)


@app.command()
def render(
    name: AnyArg,
    param: ParamOpt = None,
    variant: VariantOpt = None,
    out: Annotated[Path | None, typer.Option("--out", "-o")] = None,
    cut: Annotated[
        bool, typer.Option("--section", help="Half cut-away: remove the -Y half (front view).")
    ] = False,
) -> None:
    """Render shaded multi-view PNG (for humans *and* AI agents to inspect)."""
    from mod3l.core.render import RENDER_DIR, render_views, section

    spec = _lookup(name)
    name = spec.name
    stem = _stem(name, variant, param) + ("--section" if cut else "")
    _, shapes, colours = _scene(spec, _params(spec, variant, param), stem)
    if cut:  # one cut per shape; drop shapes wholly on the removed side, with their colour
        pairs = [(k, c) for s, c in zip(shapes, colours, strict=True) for k in section([s])]
        shapes, colours = [k for k, _ in pairs], [c for _, c in pairs]
    path = out or RENDER_DIR / f"{stem}.png"
    typer.echo(render_views(shapes, path, title=stem, colors=colours))


@app.command()
def show(
    name: AnyArg,
    param: ParamOpt = None,
    variant: VariantOpt = None,
    port: Annotated[int | None, typer.Option(help="Viewer port (default 3939).")] = None,
) -> None:
    """Send a part or assembly to the OCP CAD Viewer (VS Code extension or `make viewer`)."""
    try:
        import ocp_vscode
        from ocp_vscode.comms import get_host
    except ImportError:  # pragma: no cover
        typer.echo("ocp_vscode not installed: `uv sync` (dev group)", err=True)
        raise typer.Exit(2) from None
    spec = _lookup(name)
    name = spec.name
    labels, shapes, colours = _scene(
        spec, _params(spec, variant, param), _stem(name, variant, param)
    )
    # ocp_vscode discovers the port ($OCP_PORT → ~/.ocpvscode → 3939) but, with no viewer
    # running, it connects to port None, prints a traceback and still exits 0. Fail clearly.
    if port:
        ocp_vscode.set_port(port)
    resolved = ocp_vscode.get_port()
    if not resolved or not _listening(get_host(), resolved):
        typer.echo(
            f"No OCP CAD Viewer listening{f' on port {resolved}' if resolved else ''}.\n"
            "  VS Code: Cmd+Shift+P → 'OCP CAD Viewer: Open Viewer' (or start it in the\n"
            "           OCP sidebar's Viewer Manager), then retry.\n"
            "  Browser: `make viewer`, open http://127.0.0.1:3939/viewer, then retry.",
            err=True,
        )
        raise typer.Exit(2)
    ocp_vscode.show(*shapes, names=labels, colors=[_hex(c) for c in colours])


def _listening(host: str, port: int) -> bool:
    import socket

    try:
        with socket.create_connection((host, int(port)), timeout=0.25):
            return True
    except OSError:
        return False


@app.command()
def export(
    name: Annotated[str | None, typer.Argument(help="Part name; omit with --all.")] = None,
    param: ParamOpt = None,
    variant: VariantOpt = None,
    fmt: Annotated[
        list[str] | None, typer.Option("--format", "-f", help=f"One of {FORMATS} (repeatable).")
    ] = None,
    all_parts: Annotated[bool, typer.Option("--all", help="Every part × variant.")] = False,
    out_dir: Annotated[Path, typer.Option("--out-dir", "-o")] = EXPORT_DIR,
) -> None:
    """Export STEP / STL / 3MF. Refuses to export parts that fail checks."""
    formats = fmt or list(FORMATS)
    if all_parts:
        jobs = [
            (spec, f"{n}--{v}" if v != "default" else n, p)
            for n, spec in registry.all_parts().items()
            for v, p in spec.all_variants().items()
        ]
    elif name:
        spec = _spec(name)
        name = spec.name
        jobs = [(spec, _stem(name, variant, param), _params(spec, variant, param))]
    else:
        raise typer.BadParameter("give a part name or --all")

    failed = False
    for spec, stem, params in jobs:
        shape = spec.build(params)
        report = analyze(shape, stem)
        if not report.ok:
            typer.echo(report.summary(), err=True)
            failed = True
            continue
        for path in export_part(shape, stem, formats, out_dir):
            typer.echo(path)
    if failed:
        raise typer.Exit(1)


@app.command()
def docs(
    out: Annotated[Path, typer.Option(help="Docs source dir.")] = Path("docs"),
) -> None:
    """Generate part pages, previews and downloads under docs/parts/ (gitignored)."""
    from mod3l.docgen import generate

    for path in generate(out):
        typer.echo(path)


if __name__ == "__main__":
    app()
