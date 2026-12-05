---
paths:
  - "src/mod3l/**/*.py"
  - "tests/**/*.py"
---

# build123d idioms & pitfalls (pinned: build123d 0.14)

Verified against the installed version. When unsure about an API, check it rather than
guessing: `uv run python -c "import build123d, inspect; print(inspect.signature(build123d.X))"`.

## Two modes — both are fine, be consistent within a function
- **Builder mode** (`with BuildPart() as bp:` … `return bp.part`) — reads like a Fusion
  timeline; good for sketch→extrude→cut sequences and `Locations` patterns.
- **Algebra mode** (`body = Cylinder(...) - Box(...)`, `Pos(x,y,z) * shape`) — good for
  simple CSG and small helpers. `features.py` helpers are algebra-mode and return `Sketch`
  so they compose in both modes (`insert(sketch)` inside `BuildSketch`).

## Orientation & alignment gotchas
- `Box`, `Cylinder`, `Sphere` default to **centered on origin** in all 3 axes. For
  print orientation use `align=(Align.CENTER, Align.CENTER, Align.MIN)` (sits on Z=0).
- `Polygon` default `align` is NONE (points used as given). `Rectangle`/`Circle` center.
- Plane normals: `Plane.XY`→+Z, **`Plane.XZ`→−Y** (extrude goes toward −Y!),
  `Plane.YZ`→+X. Sketch-local (x, y) map to (X, Z) on XZ and (Y, Z) on YZ.
  Use `extrude(amount=d, both=True)` for symmetric extrusions.
- `Plane.offset(d)` moves along the plane's normal (so `Plane.XZ.offset(5)` is at Y=−5).
- `Hole(r, depth)` drills along −Z of the current location/workplane.
- `RegularPolygon(r, n, major_radius=False)` → r is the apothem (across-flats/2).

## API changes to respect (0.14)
- `add()` is deprecated → use `insert()`. Tests turn our DeprecationWarnings into errors.
- `shape.is_valid` and `shape.is_manifold` are **properties**, not methods.

## Selectors (the "click an edge" replacement)
- `part.edges().filter_by(Axis.Z)` (parallel to Z), `.filter_by(GeomType.CIRCLE)`,
  `.group_by(Axis.Z)[-1]` (topmost group), `.sort_by(Axis.X)[0]`,
  `.sort_by_distance(Vector(...))[0]` (closest to a point — robust for single picks).
- `faces().filter_by(Plane.XY)` / `.sort_by(Axis.Z)[-1]` for the top face.
- Prefer selectors that survive parameter changes (by position/geometry relative to
  params), never by index into an unsorted list.

## Robustness
- Fillet/chamfer failures (`StdFail_NotDone`) usually mean radius ≥ adjacent feature size
  or ordering: fillet before cutting features that intersect the edge, or reduce radius.
  Doing 2D fillets in the sketch (`fillet(sketch.vertices()…, r)`) is more robust.
- Coincident faces in booleans can yield invalid/ non-manifold results — overlap by a
  hair or make the cutter longer than the body (`depth` through-all).
- After any boolean, the checks (valid/manifold/n_solids) catch most kernel issues; if a
  part suddenly becomes 2 solids, a cut probably severed it.
