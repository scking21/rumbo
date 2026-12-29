#!/bin/sh
# PreToolUse hook for Bash commands: hold one that has text the user ruled out (an item's "never", see SPEC.md).
# It runs before every command, so a record without such an item costs no Python start.
record="${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
grep -q '"never"' "$record" 2>/dev/null || exit 0
exec python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" pre-write --record "$record"
