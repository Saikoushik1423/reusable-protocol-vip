#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
for t in iverilog verilator python3; do command -v $t >/dev/null || { echo "MISSING: $t"; exit 1; }; done
VENV="${VENV:-$PWD/.venv}"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"; "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r requirements.txt
fi
export VIRTUAL_ENV="$VENV"; export PATH="$VENV/bin:$PATH"
mkdir -p results
make lint; make sim; make waves
echo; echo "=== summary ==="
grep -hE '^\s+\*\* TESTS=' results/regression.log || true
echo; cat results/vip_summary.txt
echo; cat results/coverage_summary.txt
