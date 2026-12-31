#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
runner="$here/../registered/catalog-runner"
(
    cd "$runner"
    sha256sum -c SOURCE-SHA256SUMS
)
python3 -B "$runner/catalog.py" replay --out "$here"
