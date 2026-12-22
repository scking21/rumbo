#!/bin/sh
# SessionStart hook: on a Claude cloud computer, say how to bring the record over. Silent anywhere else.
[ "$CLAUDE_CODE_REMOTE" = true ] || exit 0
exec python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" doctor --brief --record "${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
