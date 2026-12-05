#!/usr/bin/env bash
# SessionStart hook: stdout is added to Claude's context.
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0
echo "## mod3l session context"
echo "Registered parts:"
uv run -q mod3l list 2>/dev/null | sed 's/^/  /' || echo "  (could not list parts — run \`uv sync\`)"
echo
echo "Uncommitted changes:"
git status --short 2>/dev/null | head -20 | sed 's/^/  /'
exit 0
