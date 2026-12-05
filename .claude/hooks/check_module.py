"""Build + check every part/variant (and assembly/variant) registered by one module file.

Usage: python check_module.py src/mod3l/parts/foo.py
Exit 1 if any build raises or any check reports errors.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from mod3l.core.assembly import all_assemblies
from mod3l.core.checks import analyze, interferences
from mod3l.core.registry import all_parts


def main(file: str) -> int:
    stem = Path(file).stem
    module = f"mod3l.parts.{stem}"
    try:
        specs = [s for s in all_parts().values() if s.module == module]
        asms = [a for a in all_assemblies().values() if a.module == module]
    except Exception:
        traceback.print_exc(limit=6)
        return 1
    if not specs and not asms:
        print(f"note: {module} registers no parts (missing @part decorator?)")
        return 0

    failed = False
    for spec in specs:
        for vname, params in spec.all_variants().items():
            label = f"{spec.name}[{vname}]"
            try:
                report = analyze(spec.build(params), label)
            except Exception as exc:
                failed = True
                print(f"[BUILD ERROR] {label}: {type(exc).__name__}: {exc}")
                traceback.print_exc(limit=4)
                continue
            failed |= not report.ok
            sx, sy, sz = report.bbox_size
            flag = "OK  " if report.ok else "FAIL"
            print(f"[{flag}] {label}: {sx:.1f}x{sy:.1f}x{sz:.1f}mm {report.volume_mm3:,.0f}mm³")
            for e in report.errors:
                print(f"    ERROR: {e}")
            for w in report.warnings:
                print(f"    warn:  {w}")
    for asm in asms:
        for vname, params in asm.all_variants().items():
            label = f"{asm.name}[{vname}]"
            try:
                placed = asm.build(params)
                clashes = interferences([(pl.label, pl.shape) for pl in placed])
            except Exception as exc:
                failed = True
                print(f"[BUILD ERROR] {label}: {type(exc).__name__}: {exc}")
                traceback.print_exc(limit=4)
                continue
            failed |= bool(clashes)
            print(f"[{'FAIL' if clashes else 'OK  '}] {label}: {len(placed)} components (assembly)")
            for c in clashes:
                print(f"    INTERFERENCE: {c}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
