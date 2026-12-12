# Printing & calibration

All printer-specific numbers live in one file: `src/mod3l/core/printing.py`.

## Printer profile

```python
PRINTER = Printer(name="prusa-mk4", build_volume=(250.0, 210.0, 220.0))
```

Currently a Prusa MK4 (stock 0.4 mm nozzle, 0.2 mm layers). Set this to your printer's usable volume. The checker fails any part that doesn't fit
as oriented. `nozzle` and `layer_height` drive `min_wall` and `min_feature`.

## Fits

Calibrated 2026-12-05 on the Prusa MK4 with the tolerance gauge, Overture PETG at
240 °C nozzle / 85 °C bed (PR #3). Re-run the gauge when you change material or brand:

| fit | per-side clearance | use | gauge result |
|---|---|---|---|
| `press` | 0.05 mm | permanent, needs force | seats with hard hand force, won't come out |
| `snug` | 0.10 mm | tight by hand, holds position | seats by hand, holds, pulls out |
| `sliding` | 0.20 mm | moves freely | tight slide (0.25 is an open slide) |
| `loose` | 0.30 mm | drop-in, hinges | sloppy |

Parts call `hole_d(nominal, "sliding")` / `pin_d(...)` instead of inlining numbers, so
**calibrating once fixes every part**. Calibration procedure:

1. Print the [tolerance gauge](parts/tolerance-gauge.md) plate **and** the
   [pin](parts/tolerance-gauge-pin.md) together, in your usual filament and profile:
   `uv run mod3l export tolerance-gauge -f 3mf && uv run mod3l export tolerance-gauge-pin -f 3mf`.
   Each hole is engraved with its per-side clearance in hundredths of a mm
   (`15` = 0.15 mm), the same unit as `CLEARANCE`.
2. Push the pin into each hole and note the **smallest label** that gives each fit:
   press (needs force), snug (tight by hand, holds), sliding (moves freely), loose (drops
   in). For finer resolution around one fit, print the `fine` variant (0.025 mm steps),
   or set `start`/`step`/`count` yourself (`-p start=0.05 -p step=0.02 -p count=8`).
3. Update `CLEARANCE` in `printing.py` and commit with the printer, filament and profile
   in the message.

To calibrate holes against **hardware** instead of printed pins, test the plate with a
steel reference of the nominal diameter (a 5 mm drill-bit shank or dowel). Use the `m3`
variants to check the small-hole end, where printed holes shrink the most.

## Hardware

`SCREWS` holds metric clearance, tap, head, nut and countersunk-head sizes for M2–M5.

`INSERTS` is the one place heat-set insert geometry lives: one row per thread, giving the
hole diameter, blind depth and the minimum plastic wall around it. Every part asks for
`heat_set_insert("M3")`, so switching insert brand or length for the project means editing
one row. Parts that hold inserts (the drive hub, the flanged bearing's flanges) size
themselves from it, and validation reports any part the new insert no longer fits.

## Printability checks

`mod3l check` reports:

- **errors** (fail tests and block export): invalid BREP, non-manifold, no volume,
  exceeds build volume.
- **warnings**: multiple solids, part not on Z=0, features below nozzle scale,
  downward-facing surface steeper than 45° (overhang or bridge area in mm²).
