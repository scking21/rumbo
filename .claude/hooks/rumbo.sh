#!/bin/sh
# Runs the Rumbo Claude adapter from this checkout's rumbo/ folder, so every Claude Code session
# on this repository, cloud sessions included, works with Rumbo. Cloud sessions do not install
# plugins a repository declares, but they do run the hooks in its .claude/settings.json.
# The hooks are the checkout's own: a change to rumbo/scripts/ takes effect on the next hook.
root="${CLAUDE_PROJECT_DIR:-.}/rumbo"
[ -f "$root/scripts/hook.py" ] || exit 0
export CLAUDE_PLUGIN_ROOT="$root"
if [ "$1" = env ]; then
    # The skill runs record.py through ${CLAUDE_PLUGIN_ROOT}; set it for the session's shell commands.
    [ -n "$CLAUDE_ENV_FILE" ] && printf 'export CLAUDE_PLUGIN_ROOT="%s"\n' "$root" >> "$CLAUDE_ENV_FILE"
    exit 0
fi
exec sh "$root/scripts/$1.sh"
