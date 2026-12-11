#!/bin/sh
set -eu
bundle=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
study=$(CDPATH= cd -- "${1:-$bundle/../registered/visual-4pm}" && pwd)
(
  cd "$study"
  echo 'c89aaf4dc3289f5dd058f04279a132c294c2d512571d0a45e83ced056f165b7a  SHA256SUMS' | sha256sum -c -
  python -B source/verify.py
)
cd "$bundle"
sha256sum -c SHA256SUMS
for reader in R01 R02 R03 R04 R05 R06
do
  cmp "run/$reader.original.txt" "run/$reader.jsonl"
done
replayed=$(mktemp)
trap 'rm -f "$replayed"' EXIT
python -B "$study/source/score.py" "$bundle/run" > "$replayed"
cmp "$replayed" run/scored.json
echo 'Replayed all six first submissions and reproduced the saved score byte for byte.'
