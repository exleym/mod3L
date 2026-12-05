"""Exporters: STEP (CAD exchange), STL / 3MF (slicers)."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from build123d import Mesher, Part, Unit, export_step, export_stl

#: Repo-relative default output directory (gitignored).
BUILD_DIR = Path("build")
EXPORT_DIR = BUILD_DIR / "exports"

FORMATS = ("step", "stl", "3mf")

#: Mesh export tolerances (mm / radians). Fine enough for FDM, small files.
LINEAR_TOL = 0.01
ANGULAR_TOL = 0.1


def export_part(
    shape: Part,
    stem: str,
    formats: Iterable[str] = FORMATS,
    out_dir: Path = EXPORT_DIR,
) -> list[Path]:
    """Export ``shape`` as ``out_dir/stem.<fmt>`` for each format. Returns written paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        path = out_dir / f"{stem}.{fmt}"
        if fmt == "step":
            ok = export_step(shape, path, unit=Unit.MM)
        elif fmt == "stl":
            ok = export_stl(shape, path, tolerance=LINEAR_TOL, angular_tolerance=ANGULAR_TOL)
        elif fmt == "3mf":
            mesher = Mesher(unit=Unit.MM)
            mesher.add_shape(shape, linear_deflection=LINEAR_TOL, angular_deflection=ANGULAR_TOL)
            mesher.write(str(path))
            ok = path.exists()
        else:
            raise ValueError(f"Unsupported format {fmt!r}; choose from {FORMATS}")
        if not ok:
            raise RuntimeError(f"Export failed: {path}")
        written.append(path)
    return written
