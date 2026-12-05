# Writing a part

Minimal complete example (`src/mod3l/parts/washer.py`):

```python
"""Flat washer. Print orientation: flat on the bed."""

from dataclasses import dataclass

from build123d import *

from mod3l.core import hole_d, part


@dataclass(frozen=True)
class WasherParams:
    bolt_d: float = 3.0
    """Nominal bolt diameter (mm)."""
    outer_d: float = 8.0
    """Outer diameter (mm)."""
    thickness: float = 1.6
    """Thickness (mm)."""

    def __post_init__(self) -> None:
        if self.outer_d <= hole_d(self.bolt_d, "loose") + 1.6:
            raise ValueError("outer_d leaves less than 0.8 mm of ring")


@part("washer", WasherParams, summary="Flat washer", variants={"m5": {"bolt_d": 5, "outer_d": 12}})
def build(p: WasherParams) -> Part:
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    ring = Cylinder(p.outer_d / 2, p.thickness, align=up)
    return ring - Cylinder(hole_d(p.bolt_d, "loose") / 2, p.thickness, align=up)
```

That's all it takes. The part now appears in `mod3l list`, is covered by the contract
tests, and gets a docs page. Then add `tests/parts/test_washer.py` to pin down behaviour.

## Checklist

- [ ] Module docstring: purpose + print orientation
- [ ] Frozen params dataclass, every field defaulted and docstringed, `__post_init__` validation
- [ ] Clearances from `mod3l.core.printing`, no magic tolerances
- [ ] Rests on Z=0, horizontal holes are teardrops, no unsupported >45° overhangs
- [ ] Variants for real configurations
- [ ] Render inspected; behaviour tests written

## Builder vs algebra mode

See `l_bracket.py` (builder: sketch → extrude → holes, reads like a Fusion timeline) and
`spacer.py` (algebra: CSG expressions). Pick whichever reads better for the part.
