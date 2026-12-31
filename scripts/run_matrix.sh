#!/usr/bin/env bash
# Runs the full policy comparison. The defaults take about 1.5 hours.
#   RUNS=10 FAILS="1 2 5" GROUP_SIZES="50 200 500" SPACINGS="0 100" \
#       scripts/run_matrix.sh
set -u
cd "$(dirname "$0")/.."
RUNS=${RUNS:-5}
FAILS=${FAILS:-"1 5"}
GROUP_SIZES=${GROUP_SIZES:-"200"}
SPACINGS=${SPACINGS:-"0 100"}
BATCH=${BATCH:-40}
for S in $SPACINGS; do
  for F in $FAILS; do
    for G in $GROUP_SIZES; do
      export SPACING_MS=$S
      echo "== failures=$F groups=$G spacing=${S}ms =="
      RECAP_COALESCE_MS=0  RECAP_ORDER=fifo     RECAP_BATCH_FLOWS=0        scripts/run_t3.sh "$F" "$G" "$RUNS"   # Baseline A
      RECAP_COALESCE_MS=50 RECAP_ORDER=fifo     RECAP_BATCH_FLOWS=0        scripts/run_t3.sh "$F" "$G" "$RUNS"   # grouping
      RECAP_COALESCE_MS=50 RECAP_ORDER=priority RECAP_BATCH_FLOWS=0        scripts/run_t3.sh "$F" "$G" "$RUNS"   # Baseline C
      RECAP_COALESCE_MS=50 RECAP_ORDER=fifo     RECAP_BATCH_FLOWS=$BATCH   scripts/run_t3.sh "$F" "$G" "$RUNS"   # Baseline B
      RECAP_COALESCE_MS=50 RECAP_ORDER=priority RECAP_BATCH_FLOWS=$BATCH   scripts/run_t3.sh "$F" "$G" "$RUNS"   # priority + batches
      RECAP_COALESCE_MS=50 RECAP_ORDER=rbps     RECAP_BATCH_FLOWS=$BATCH   scripts/run_t3.sh "$F" "$G" "$RUNS"   # ReCap RBPS
    done
  done
done
python3 scripts/summarize.py results/t3_burst.csv
