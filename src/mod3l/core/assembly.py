"""Assemblies: registered parts placed together, for viewing, rendering and fit tests.

An assembly never owns geometry. Its builder returns :class:`Component` entries that
point at **registered parts** (name + params) and say where each one goes, so the
assembly shows exactly the geometry that gets printed, tested and exported.

Example::

    @dataclass(frozen=True)
    class KitParams:
        hole: int = 4

    @assembly("tolerance-gauge-kit", KitParams, summary="Pin seated in the gauge")
    def kit(p: KitParams) -> list[Component]:
        return [
            Component("tolerance-gauge", ToleranceGaugeParams(), Pos(0, 0, 6)),
            Component("tolerance-gauge-pin", ToleranceGaugePinParams()),
        ]

Each part keeps its own print orientation (resting on Z=0); the component's
``location`` moves it into its assembled position. In Fusion terms this is an
assembly of linked components with fixed joints; there are no joints or constraints
here, just placements computed from the same params the parts use.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from build123d import Location, Part

from mod3l.core import registry
from mod3l.core.registry import Spec


@dataclass(frozen=True)
class Component:
    """One placed instance of a registered part."""

    part: str
    """Registered part name."""
    params: Any = None
    """Params for that part (``None`` = the part's defaults)."""
    location: Location = field(default_factory=Location)
    """Where the part goes, relative to its print orientation."""
    label: str = ""
    """Instance label shown in the viewer (defaults to the part name)."""


@dataclass(frozen=True)
class Placed:
    """A built component: its shape is already moved into place."""

    label: str
    part: str
    params: Any
    shape: Part


AssemblyBuilder = Callable[[Any], list[Component]]


@dataclass(frozen=True)
class AssemblySpec(Spec):
    """A registered assembly: ``builder(params) -> list[Component]``."""

    def components(self, params: Any = None, **overrides: Any) -> list[Component]:
        comps = self.builder(self.resolve_params(params, **overrides))
        if not comps:
            raise ValueError(f"assembly {self.name!r} returned no components")
        return comps

    def build(self, params: Any = None, **overrides: Any) -> list[Placed]:
        """Build every component in place. Identical (part, params) pairs build once."""
        cache: dict[tuple[str, Any], Part] = {}
        placed = []
        for i, c in enumerate(self.components(params, **overrides)):
            spec = registry.get(c.part)
            p = spec.default_params() if c.params is None else c.params
            if (c.part, p) not in cache:
                cache[(c.part, p)] = spec.build(p)
            label = c.label or f"{c.part}-{i:02d}"
            placed.append(Placed(label, c.part, p, c.location * cache[(c.part, p)]))
        return placed


def bom(placed: list[Placed]) -> Counter[tuple[str, Any]]:
    """Bill of materials: how many of each distinct (part, params) to print."""
    return Counter((p.part, p.params) for p in placed)


_ASSEMBLIES: dict[str, AssemblySpec] = {}


def assembly(
    name: str,
    params_cls: type,
    *,
    summary: str = "",
    tags: tuple[str, ...] = (),
    variants: Mapping[str, Mapping[str, Any]] | None = None,
) -> Callable[[AssemblyBuilder], AssemblyBuilder]:
    """Decorator registering an assembly builder. Returns the builder unchanged."""

    def deco(fn: AssemblyBuilder) -> AssemblyBuilder:
        if name in _ASSEMBLIES and _ASSEMBLIES[name].module != fn.__module__:
            raise ValueError(f"Duplicate assembly name {name!r}")
        _ASSEMBLIES[name] = AssemblySpec(
            name=name,
            params_cls=params_cls,
            builder=fn,
            summary=summary or registry._first_line(fn.__doc__),
            tags=tags,
            variants=dict(variants or {}),
            module=fn.__module__,
        )
        return fn

    if not hasattr(params_cls, "__dataclass_fields__"):
        raise TypeError(f"params_cls for {name!r} must be a dataclass")
    return deco


def all_assemblies() -> dict[str, AssemblySpec]:
    registry.discover()
    clash = set(_ASSEMBLIES) & set(registry._REGISTRY)
    if clash:
        raise ValueError(f"names used by both a part and an assembly: {sorted(clash)}")
    return dict(sorted(_ASSEMBLIES.items()))


def get_assembly(name: str) -> AssemblySpec:
    found = all_assemblies()
    try:
        return found[name]
    except KeyError:
        raise KeyError(f"No assembly named {name!r}. Available: {', '.join(found)}") from None


def lookup(name: str) -> registry.PartSpec | AssemblySpec:
    """A part (by name or module path) or an assembly (by name)."""
    if name in all_assemblies():
        return _ASSEMBLIES[name]
    return registry.get(name)
