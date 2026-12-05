"""Stop hook: before Claude ends a turn that touched Python, run the fast test suite.

If tests fail, exit 2 so Claude keeps working (stderr is fed back). Guarded by
``stop_hook_active`` so it can never loop: a second consecutive stop is allowed
through and the failure is reported to the user instead.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))


def _python_changed() -> bool:
    res = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", "src", "tests"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return any(line.rstrip().endswith(".py") for line in res.stdout.splitlines())


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    if payload.get("stop_hook_active") or not _python_changed():
        return 0
    res = subprocess.run(
        [
            "uv",
            "run",
            "-q",
            "pytest",
            "-q",
            "-x",
            "-m",
            "not slow",
            "-n",
            "auto",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    if res.returncode not in (0, 5):  # 5 = no tests collected
        tail = "\n".join((res.stdout + res.stderr).strip().splitlines()[-40:])
        print(f"Fast test suite is failing; fix before finishing:\n{tail}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
