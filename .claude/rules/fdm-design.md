---
paths:
  - "src/mod3l/parts/**/*.py"
  - "src/mod3l/core/features.py"
---

# FDM design rules (apply when designing or reviewing parts)

All numbers come from `mod3l.core.printing` — `PRINTER` (nozzle, layer, build volume),
`fit()` / `hole_d()` / `pin_d()` and `SCREWS`. Never inline tolerances.

- **Walls:** ≥ `PRINTER.min_wall` (2 perimeters); structural walls ≥ 3–4 perimeters
  (1.2–1.6 mm @0.4). Validate minimums in the params `__post_init__`.
- **Overhangs:** ≤45° from vertical is self-supporting. Prefer chamfers to fillets on
  downward-facing edges; fillets are fine on vertical edges and top edges.
- **Horizontal holes:** `features.teardrop` (point up). Vertical holes print round but
  slightly undersized — clearance holes from `SCREWS[...].clearance_d` already allow for it.
- **Bridges:** short flat ceilings (nut traps, slots) are OK up to ~10–15 mm; the checker
  reports them as overhang area — mention it, don't panic.
- **Bottom edge:** a 0.4–0.6 mm chamfer on the bed-contact outline compensates elephant's
  foot and looks better.
- **Strength:** layers are weak in tension along Z. Orient so loads run along layers;
  add gussets/fillets at inside corners that carry load.
- **Hardware:** heat-set inserts (`heat_set_insert(thread)`: `hole_d`, `depth`, `wall`;
  never hard-code insert sizes) for anything reassembled;
  nut traps for one-off clamping; self-tap (`tap_d`) only for low-cycle joints.
- **Mating parts:** model both nominal and use `fit()` on the *one* part that gets the
  clearance (usually the hole). Write a test that asserts the clearance exists.
- **Text/emboss:** ≥ 0.6 mm stroke, ≥ 0.4 mm depth; deboss on top faces prints best.
- Suggest slicer settings (orientation is already set; walls, infill %, supports y/n)
  when presenting a finished part.
