"""Part registry.

Every printable part in ``mod3l.parts`` registers itself with :func:`part`. The
registry is what makes the CLI, the generic test suite, and the docs generator
work without anyone maintaining a list by hand.

A part is:

* a **frozen dataclass** of parameters (all fields have defaults, units in mm), and
* a **builder function** ``(params) -> build123d.Part``.

Example::

    @dataclass(frozen=True)
    class SpacerParams:
        outer_d: float = 10.0
        height: float = 5.0

    @part("spacer", SpacerParams, summary="Round spacer")
    def build(p: SpacerParams) -> Part:
        return Cylinder(p.outer_d / 2, p.height)
"""

from __future__ import annotations

import dataclasses
import importlib
import pkgutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, get_type_hints

from build123d import Part

Builder = Callable[[Any], Part]


@dataclass(frozen=True)
class Spec:
    """Metadata + params handling shared by parts and assemblies."""

    name: str
    params_cls: type
    builder: Builder
    summary: str = ""
    tags: tuple[str, ...] = ()
    #: Named parameter variants exercised by the generic tests and exported by
    #: ``mod3l export --all``. The default params are always included as "default".
    variants: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    module: str = ""

    def default_params(self) -> Any:
        return self.params_cls()

    def make_params(self, overrides: Mapping[str, Any] | None = None) -> Any:
        """Build a params instance, coercing string overrides (from the CLI) to field types."""
        overrides = dict(overrides or {})
        hints = get_type_hints(self.params_cls)
        names = {f.name for f in dataclasses.fields(self.params_cls)}
        unknown = set(overrides) - names
        if unknown:
            raise KeyError(
                f"Unknown parameter(s) for {self.name!r}: {sorted(unknown)}. Valid: {sorted(names)}"
            )
        coerced = {k: _coerce(v, hints.get(k, str)) for k, v in overrides.items()}
        return dataclasses.replace(self.default_params(), **coerced)

    def resolve_params(self, params: Any = None, **overrides: Any) -> Any:
        """A params instance from ``params`` and/or keyword overrides."""
        if params is None:
            return self.make_params(overrides)
        return dataclasses.replace(params, **overrides) if overrides else params

    def all_variants(self) -> dict[str, Any]:
        """``{variant_name: params}`` including ``"default"``."""
        out = {"default": self.default_params()}
        for vname, overrides in self.variants.items():
            out[vname] = self.make_params(overrides)
        return out


@dataclass(frozen=True)
class PartSpec(Spec):
    """A registered printable part: ``builder(params) -> Part``."""

    def build(self, params: Any = None, **overrides: Any) -> Part:
        """Build the part from a params instance and/or keyword overrides."""
        result = self.builder(self.resolve_params(params, **overrides))
        if not isinstance(result, Part):
            raise TypeError(
                f"Builder for {self.name!r} returned {type(result).__name__}, expected "
                "build123d.Part (use `builder.part` when using BuildPart)."
            )
        return result


def _coerce(value: Any, typ: Any) -> Any:
    if not isinstance(value, str):
        return value
    if typ is bool:
        return value.lower() in {"1", "true", "yes", "y", "on"}
    if typ in (int, float):
        return typ(value)
    return value


def _first_line(doc: str | None) -> str:
    lines = (doc or "").strip().splitlines()
    return lines[0] if lines else ""


_REGISTRY: dict[str, PartSpec] = {}


def part(
    name: str,
    params_cls: type,
    *,
    summary: str = "",
    tags: tuple[str, ...] = (),
    variants: Mapping[str, Mapping[str, Any]] | None = None,
) -> Callable[[Builder], Builder]:
    """Decorator registering a part builder. Returns the builder unchanged."""
    if not dataclasses.is_dataclass(params_cls):
        raise TypeError(f"params_cls for {name!r} must be a dataclass")

    def deco(fn: Builder) -> Builder:
        if name in _REGISTRY and _REGISTRY[name].module != fn.__module__:
            raise ValueError(
                f"Duplicate part name {name!r} ({fn.__module__} vs {_REGISTRY[name].module})"
            )
        _REGISTRY[name] = PartSpec(
            name=name,
            params_cls=params_cls,
            builder=fn,
            summary=summary or _first_line(fn.__doc__),
            tags=tags,
            variants=dict(variants or {}),
            module=fn.__module__,
        )
        return fn

    return deco


def discover(package: str = "mod3l.parts") -> None:
    """Import every module under ``package`` so their ``@part`` decorators run."""
    pkg = importlib.import_module(package)
    for info in pkgutil.walk_packages(pkg.__path__, prefix=f"{package}."):
        importlib.import_module(info.name)


def all_parts() -> dict[str, PartSpec]:
    discover()
    return dict(sorted(_REGISTRY.items()))


def get(name: str) -> PartSpec:
    """Look up a part by registered name, or by the path of the module that defines it.

    Accepting a path lets editor tasks pass the open file (``${file}`` in VS Code) without
    knowing the part name. A path must resolve to a module under ``mod3l.parts`` that
    registers exactly one part; for multi-part modules, use the part name.
    """
    parts = all_parts()
    if name.endswith(".py"):
        return _get_by_path(name, parts)
    try:
        return parts[name]
    except KeyError:
        raise KeyError(f"No part named {name!r}. Available: {', '.join(parts)}") from None


def _get_by_path(path: str, parts: Mapping[str, PartSpec]) -> PartSpec:
    pkg_dir = Path(importlib.import_module("mod3l.parts").__path__[0]).resolve()
    try:
        rel = Path(path).resolve().relative_to(pkg_dir).with_suffix("")
    except ValueError:
        raise KeyError(f"{path} is not a part module (expected a file under {pkg_dir})") from None
    module = ".".join(("mod3l.parts", *rel.parts))
    matches = [s for s in parts.values() if s.module == module]
    if len(matches) != 1:
        found = ", ".join(s.name for s in matches) or "none"
        raise KeyError(f"{path} registers {len(matches)} parts ({found}); pass a part name")
    return matches[0]
