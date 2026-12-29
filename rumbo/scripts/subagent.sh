#!/bin/sh
# SubagentStart hook: give a subagent the user's decisions, which its own conversation does not have.
[ -f "${CLAUDE_PROJECT_DIR}/.rumbo/record.json" ] || exit 0
exec python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" brief --record "${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
