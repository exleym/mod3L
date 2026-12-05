# Printing & calibration

All printer-specific numbers live in one file: `src/mod3l/core/printing.py`.

## Printer profile

```python
PRINTER = Printer(name="prusa-mk4", build_volume=(250.0, 210.0, 220.0))
```

Currently a Prusa MK4 (stock 0.4 mm nozzle, 0.2 mm layers). Set this to your printer's usable volume. The checker fails any part that doesn't fit
as oriented. `nozzle` and `layer_height` drive `min_wall` and `min_feature`.

## Fits

| fit | per-side clearance | use |
|---|---|---|
| `press` | 0.05 mm | permanent, needs force |
| `snug` | 0.10 mm | tight by hand, holds position |
| `sliding` | 0.20 mm | moves freely |
| `loose` | 0.35 mm | drop-in, hinges |

Parts call `hole_d(nominal, "sliding")` / `pin_d(...)` instead of inlining numbers, so
**calibrating once fixes every part**. Calibration procedure:

1. Print a tolerance gauge: pins and holes stepping by 0.05 mm, in your usual
   filament and profile. (A good first part to design here!)
2. Find the smallest clearance that gives each fit.
3. Update `CLEARANCE` in `printing.py`, commit with the printer/filament in the message.

## Hardware

`SCREWS` holds metric clearance, tap, head, nut, and heat-set insert sizes for M2–M5.
Check `insert_d` against the inserts you actually buy, since they vary by brand.

## Printability checks

`mod3l check` reports:

- **errors** (fail tests and block export): invalid BREP, non-manifold, no volume,
  exceeds build volume.
- **warnings**: multiple solids, part not on Z=0, features below nozzle scale,
  downward-facing surface steeper than 45° (overhang or bridge area in mm²).
