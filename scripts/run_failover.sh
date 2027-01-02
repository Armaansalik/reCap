#!/usr/bin/env bash
# Fast failover off and on, with 1, 2 and 5 failures (5 rounds, 30 runs).
set -u
cd "$(dirname "$0")/.."
CSV=results/t3_burst.csv
KEEP=results/t3_burst.keep
OUT=results/failover.csv
[ ! -f "$KEEP" ] || { echo "$KEEP exists: move it back to $CSV first"; exit 1; }
[ ! -f "$OUT" ] || { echo "$OUT exists: move it aside first"; exit 1; }
sudo -v || exit 1
[ ! -f "$CSV" ] || mv "$CSV" "$KEEP"
restore() {
  [ ! -f "$CSV" ] || mv "$CSV" "$OUT"
  [ ! -f "$KEEP" ] || mv "$KEEP" "$CSV"
}
trap restore EXIT
trap 'exit 130' INT TERM
for r in 1 2 3 4 5; do
  for f in 1 2 5; do
    for p in 0 1; do
      RECAP_PROTECT=$p RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh "$f" 200 1
    done
  done
done
trap - EXIT
restore
python3 scripts/summarize.py "$OUT"
