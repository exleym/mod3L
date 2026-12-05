"""PostToolUse hook (Edit|Write|MultiEdit).

1. ruff format + ruff check --fix on any edited .py file.
2. If the file is a part module, build every part/variant it registers and run
   printability checks. Failures exit 2 so the error is fed straight back to
   Claude while the change is fresh, instead of surfacing at test time.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
PARTS_DIR = ROOT / "src" / "mod3l" / "parts"


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    raw = (payload.get("tool_input") or {}).get("file_path")
    if not raw:
        return 0
    path = Path(raw).resolve()
    if path.suffix != ".py" or not path.exists():
        return 0

    subprocess.run(["uv", "run", "-q", "ruff", "format", "-q", str(path)], cwd=ROOT, check=False)
    lint = subprocess.run(
        ["uv", "run", "-q", "ruff", "check", "--fix", "-q", str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    problems: list[str] = []
    if lint.returncode != 0:
        problems.append(f"ruff found issues it could not auto-fix:\n{lint.stdout}{lint.stderr}")

    if PARTS_DIR in path.parents and path.name != "__init__.py":
        check = subprocess.run(
            [
                "uv",
                "run",
                "-q",
                "python",
                str(Path(__file__).with_name("check_module.py")),
                str(path),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=240,
        )
        out = (check.stdout + check.stderr).strip()
        if check.returncode != 0:
            problems.append(f"part geometry check FAILED for {path.name}:\n{out}")
        elif out:
            # Success: hand Claude the compact report (sizes, warnings) as context.
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PostToolUse",
                            "additionalContext": f"mod3l geometry check for {path.name}:\n{out}",
                        }
                    }
                )
            )

    if problems:
        print("\n\n".join(problems), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
