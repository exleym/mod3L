"""CLI smoke tests (also cover render + docgen end-to-end)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from mod3l.cli import app

runner = CliRunner()


def test_list_json():
    res = runner.invoke(app, ["list", "--json"])
    assert res.exit_code == 0, res.output
    out = json.loads(res.output)
    assert set(out) == {"parts", "assemblies"}  # names only below each key: safe to iterate
    assert "l-bracket" in out["parts"]
    assert "tolerance-gauge-kit" in out["assemblies"]


def test_check_with_overrides():
    res = runner.invoke(app, ["check", "spacer", "-p", "height=12", "--json"])
    assert res.exit_code == 0, res.output
    (report,) = json.loads(res.output)
    assert report["ok"] and abs(report["bbox_size"][2] - 12) < 1e-6


def test_check_all_variants():
    res = runner.invoke(app, ["check", "l-bracket", "--all-variants"])
    assert res.exit_code == 0, res.output
    assert "[m4-heavy]" in res.output


def test_bad_param_and_unknown_part():
    assert runner.invoke(app, ["check", "spacer", "-p", "nope=1"]).exit_code != 0
    assert runner.invoke(app, ["check", "does-not-exist"]).exit_code != 0


def test_export_and_render(tmp_path):
    res = runner.invoke(app, ["export", "spacer", "-f", "stl", "-f", "step", "-o", str(tmp_path)])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "spacer.stl").stat().st_size > 0
    assert (tmp_path / "spacer.step").stat().st_size > 0

    png = tmp_path / "r.png"
    res = runner.invoke(app, ["render", "spacer", "-o", str(png)])
    assert res.exit_code == 0, res.output
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_docs_generation(tmp_path, monkeypatch):
    # One part exercises every step (page, renders, downloads, index). Generating the whole
    # catalogue here took minutes and grows with every part; the docs workflow does that.
    from mod3l import docgen
    from mod3l.core import get

    only = {"l-bracket": get("l-bracket")}
    monkeypatch.setattr(docgen.registry, "all_parts", lambda: only)
    res = runner.invoke(app, ["docs", "--out", str(tmp_path)])
    assert res.exit_code == 0, res.output
    page = (tmp_path / "parts" / "l-bracket.md").read_text(encoding="utf-8")
    assert "## Parameters" in page and "`thickness`" in page
    assert "Wall thickness" in page  # field docstring picked up
    assert (tmp_path / "parts" / "img" / "l-bracket.png").exists()
    assert (tmp_path / "parts" / "files" / "l-bracket.step").exists()


def test_part_by_path_uses_registered_name():
    import mod3l.parts

    path = Path(mod3l.parts.__path__[0]) / "spacer.py"
    res = runner.invoke(app, ["check", str(path)])
    assert res.exit_code == 0, res.output
    assert res.output.startswith("[OK] spacer[default]")


def test_unknown_part_is_usage_error_not_traceback():
    res = runner.invoke(app, ["check", "does-not-exist"])
    assert res.exit_code == 2, res.output  # click's usage-error code; a crash would be 1
    assert "No part named 'does-not-exist'" in res.output


def test_show_without_viewer_fails_cleanly(monkeypatch):
    # ocp_vscode alone would print a traceback (port None) and exit 0.
    import mod3l.cli

    monkeypatch.setattr(mod3l.cli, "_listening", lambda host, port: False)
    res = runner.invoke(app, ["show", "spacer"])
    assert res.exit_code == 2, res.output
    assert "No OCP CAD Viewer listening" in res.output


def test_list_includes_assemblies():
    res = runner.invoke(app, ["list"])
    assert res.exit_code == 0 and "assemblies:" in res.output


def test_check_assembly_reports_bom_and_passes():
    res = runner.invoke(app, ["check", "tolerance-gauge-kit", "--json"])
    assert res.exit_code == 0, res.output
    (report,) = json.loads(res.output)
    assert report["ok"] and not report["interferences"]
    assert {b["part"]: b["qty"] for b in report["bom"]} == {
        "tolerance-gauge": 1,
        "tolerance-gauge-pin": 1,
    }


def test_render_section_for_part_and_assembly(tmp_path):
    for name in ("spacer", "tolerance-gauge-kit"):
        out = tmp_path / f"{name}.png"
        res = runner.invoke(app, ["render", name, "--section", "-o", str(out)])
        assert res.exit_code == 0, res.output
        assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_export_rejects_assemblies():
    # You print parts, not assemblies: export stays parts-only.
    res = runner.invoke(app, ["export", "tolerance-gauge-kit"])
    assert res.exit_code == 2, res.output
