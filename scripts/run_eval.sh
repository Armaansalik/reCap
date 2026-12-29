#!/usr/bin/env bash
# Compare all policies, 5 failures, 600 groups. Usage: scripts/run_eval.sh [rounds]
set -eu
cd "$(dirname "$0")/.."
[ ! -f results/eval.csv ] || { echo "rename results/eval.csv first"; exit 1; }
[ ! -f results/t3_burst.keep ] || { echo "results/t3_burst.keep exists"; exit 1; }
[ ! -f results/t3_burst.csv ] || mv results/t3_burst.csv results/t3_burst.keep
restore() {
  [ ! -f results/t3_burst.csv ] || mv results/t3_burst.csv results/eval.csv
  [ ! -f results/t3_burst.keep ] || mv results/t3_burst.keep results/t3_burst.csv
}
trap restore EXIT
trap 'exit 130' INT TERM
for round in $(seq 1 "${1:-10}"); do
  echo "=== round $round ==="
  RECAP_COALESCE_MS=0  scripts/run_t3.sh 5 200 1
  RECAP_COALESCE_MS=50 scripts/run_t3.sh 5 200 1
  RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh 5 200 1
  for s in fifo fixed rbps; do
    RECAP_COALESCE_MS=50 RECAP_SCHED=$s scripts/run_t3.sh 5 200 1
  done
done
python3 - <<'PY'
import csv
rows = list(csv.DictReader(open("results/t3_burst.csv")))
print("%-16s %6s %6s %6s  runs" % ("policy", "P1", "P2", "P3"))
for p in dict.fromkeys(r["policy"] for r in rows):
    g = [r for r in rows if r["policy"] == p]
    m = [sum(float(r[c + "_outage_ms"]) for r in g) / len(g) for c in ("p1", "p2", "p3")]
    print("%-16s %6.0f %6.0f %6.0f  %d" % ((p,) + tuple(m) + (len(g),)))
PY
