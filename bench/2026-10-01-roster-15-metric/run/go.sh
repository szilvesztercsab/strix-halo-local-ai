#!/usr/bin/env bash
# Launch the overnight sweep. Gates first: a harness that cannot grade a known
# answer must not be allowed to grade nine models for eight hours.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== gate 1: probe checkers =="
python3 probes/test_probes.py
echo "== gate 2: coder fixtures discriminate =="
python3 run/test_sandbox.py | tail -1
echo "== rebuilding fixtures =="
python3 run/make_fixtures.py >/dev/null
python3 run/make_sandbox.py /home/user/.cache/bench-sandbox >/dev/null
echo "== launching =="
exec nice -n 10 ionice -c3 python3 -u run/orchestrate.py "$@"
