#!/bin/sh
# SessionStart hook: on a Claude cloud computer, or wherever RUMBO_KEEP_DIR names a keep, bring this project's
# kept record back or say how to bring one over. Silent anywhere else, and silent when a record is already here.
[ "$CLAUDE_CODE_REMOTE" = true ] || [ -n "$RUMBO_KEEP_DIR" ] || exit 0
exec python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" doctor --brief --record "${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
