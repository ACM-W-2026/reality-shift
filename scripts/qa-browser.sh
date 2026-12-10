#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec npm --prefix "$ROOT/frontend" run test:qa -- "$@"
