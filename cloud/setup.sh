#!/bin/sh
# Install the Rumbo skill, which needs Python 3.9 or later and no hooks.
#   setup.sh                 for this computer's user: ~/.agents/skills and ~/.claude/skills
#   setup.sh --project DIR   into a repository, for every cloud task that clones it
# Safe to run again: it replaces only the rumbo skill folders it installed.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$HOME
case "${1:-}" in
    --project) base=$(cd "${2:?--project needs a folder}" && pwd) ;;
    "") ;;
    *) echo "usage: setup.sh [--project DIR]" >&2; exit 2 ;;
esac
[ "$base" != "$repo" ] || { echo "rumbo: this repository already has the skill" >&2; exit 2; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || {
    echo "rumbo: Python 3.9 or later is needed as python3" >&2; exit 1; }
mark=INSTALLED-BY-RUMBO-SETUP
for home in .agents .claude; do
    skill=$base/$home/skills/rumbo
    if { [ -e "$skill" ] || [ -L "$skill" ]; } && [ ! -f "$skill/$mark" ]; then
        echo "rumbo: $skill was not installed by this script; nothing was changed" >&2; exit 1
    fi
done
for home in .agents .claude; do
    skill=$base/$home/skills/rumbo
    fresh=$skill.new.$$
    mkdir -p "$fresh/scripts"
    cp "$repo/.agents/skills/rumbo/SKILL.md" "$repo/LICENSE" "$fresh/"
    for name in record capture activity_log cloud join; do cp "$repo/rumbo/scripts/$name.py" "$fresh/scripts/"; done
    for name in schedule core capacity compression; do cp "$repo/rumbo/$name.py" "$fresh/"; done
    echo __pycache__/ > "$fresh/.gitignore"
    echo "cloud/setup.sh replaces this whole folder when it runs again." > "$fresh/$mark"
    rm -rf "$skill"
    mv "$fresh" "$skill"
    echo "rumbo: installed $skill"
done
python3 "$base/.agents/skills/rumbo/scripts/record.py" doctor --record "$base/.rumbo/record.json" | sed -n '1,2p'
