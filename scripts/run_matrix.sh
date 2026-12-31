#!/usr/bin/env bash
# 3 scenarios x 5 methods x RUNS (default 5) = 75 runs.
set -eu
cd "$(dirname "$0")/.."
[ ! -f results/matrix.csv ] && [ ! -f results/t3_burst.keep ] || { echo "check results/matrix.csv and t3_burst.keep"; exit 1; }
[ ! -f results/t3_burst.csv ] || mv results/t3_burst.csv results/t3_burst.keep
restore() {
  [ ! -f results/t3_burst.csv ] || mv results/t3_burst.csv results/matrix.csv
  [ ! -f results/t3_burst.keep ] || mv results/t3_burst.keep results/t3_burst.csv
}
trap restore EXIT
trap 'exit 130' INT TERM
for round in $(seq 1 "${RUNS:-5}"); do
  for scenario in "1 0" "5 0" "5 100"; do
    read -r f gap <<< "$scenario"
    export SPACING_MS=$gap
    echo "=== round $round: $f failure(s), ${gap} ms apart ==="
    RECAP_COALESCE_MS=0  scripts/run_t3.sh "$f" 200 1
    RECAP_COALESCE_MS=50 scripts/run_t3.sh "$f" 200 1
    RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh "$f" 200 1
    RECAP_COALESCE_MS=50 RECAP_SCHED=fifo scripts/run_t3.sh "$f" 200 1
    RECAP_COALESCE_MS=50 RECAP_SCHED=rbps scripts/run_t3.sh "$f" 200 1
  done
done
python3 scripts/summarize.py results/t3_burst.csv
