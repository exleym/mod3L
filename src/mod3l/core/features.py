"""Reusable FDM-friendly features (algebra-mode helpers returning Sketch/Part)."""

from __future__ import annotations

import math

from build123d import Align, Circle, Polygon, RegularPolygon, Sketch


def teardrop(radius: float) -> Sketch:
    """Circle with a 45° point toward local +Y, centered on the origin.

    Use for holes whose axis is horizontal in print orientation: the pointed top
    prints without support where a round hole would sag. Orient the sketch's
    plane so local +Y maps to world +Z (e.g. ``Plane.YZ`` or ``Plane.XZ``).
    """
    k = radius / math.sqrt(2)
    cap = Polygon((0, 0), (k, k), (0, radius * math.sqrt(2)), (-k, k), align=None)
    return Circle(radius) + cap


def hex_pocket(across_flats: float) -> Sketch:
    """Hexagon sized by across-flats (nut traps). Flats parallel to local X."""
    return RegularPolygon(across_flats / 2, 6, major_radius=False, align=(Align.CENTER,) * 2)


def clearance_label(clearance: float) -> str:
    """Per-side clearance (mm) → engraved label in hundredths of a mm: 0.15 → "15".

    The unit of ``printing.CLEARANCE``, so a printed test piece reads straight across.
    """
    return f"{round(clearance * 100, 2) + 0.0:g}"  # + 0.0 turns -0.0 into 0.0
