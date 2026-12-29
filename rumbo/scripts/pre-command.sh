#!/bin/sh
# PreToolUse hook for Bash commands, which agents also use to write files. It runs before every command, so it
# starts Python only when there is something to look at: a here-document (a file may be written), a record item
# that rules out exact text ("never"), or a message the user typed while the agent worked. See SPEC.md.
record="${CLAUDE_PROJECT_DIR}/.rumbo/record.json"
input=$(cat)
case "$input" in
  *'<<'*) ;;
  *)
    [ -f "$record" ] || exit 0
    if ! grep -q '"never"' "$record" 2>/dev/null; then
      transcript=${input#*\"transcript_path\":}
      transcript=${transcript#*\"}
      transcript=${transcript%%\"*}
      [ -f "$transcript" ] && tail -c 65536 "$transcript" | grep -q '"queued_command"' || exit 0
    fi
    ;;
esac
printf '%s' "$input" | python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" pre-write --record "$record"
