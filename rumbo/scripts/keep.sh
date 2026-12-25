#!/bin/sh
# Stop hook: save the decision record to the project keep, a folder that outlives a cloud computer, so the next
# computer starts with it. Prints nothing and never blocks; silent where there is no keep or no record.
case "$RUMBO_KEEP" in off|OFF|Off|0|no|false) exit 0 ;; esac
if [ -z "$RUMBO_KEEP_DIR" ]; then
  [ "$CLAUDE_CODE_REMOTE" = true ] && [ -d /mnt/project-files ] || exit 0
fi
record="${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
[ -f "$record" ] || exit 0
# Unchanged since it was last saved: nothing to do, and no Python start.
[ -f "${CLAUDE_PROJECT_DIR}/.rumbo/keep.json" ] && [ ! "$record" -nt "${CLAUDE_PROJECT_DIR}/.rumbo/keep.json" ] && exit 0
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" keep --record "$record" >/dev/null 2>&1
exit 0
