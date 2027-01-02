#!/usr/bin/env bash
# Usage: scripts/run_t3.sh FAILURES GROUPS_PER_SERVICE [RUNS]
#   e.g. scripts/run_t3.sh 5 200 3
set -u
cd "$(dirname "$0")/.."
F=${1:?failures: 1, 2 or 5}
G=${2:?groups per service}
RUNS=${3:-3}
mkdir -p logs
C=${RECAP_COALESCE_MS:-0}
O=${RECAP_ORDER:-fifo}
POLICY=baseline_a
[ "$C" -gt 0 ] && POLICY="coalesce_${C}ms"
[ "$O" = priority ] && POLICY="priority_${C}ms"
A=${RECAP_ADAPTIVE:-0}
[ "$A" = 1 ] && POLICY="adaptive_${C}ms"
S=${RECAP_SCHED:-off}
[ "$S" = off ] || POLICY="sched_${S}"
PR=${RECAP_PROTECT:-0}
[ "$PR" = 1 ] && POLICY="${POLICY}_ff"
SP=${SPACING_MS:-0}
[ "$SP" -gt 0 ] && POLICY="${POLICY}_s${SP}"
for i in $(seq 1 "$RUNS"); do
  id="t3-f${F}-g${G}-c${C}-${O}-${S}-${SP}-a${A}-p${PR}-${i}"
  sudo mn -c >/dev/null 2>&1
  RECAP_SCHED=$S RECAP_ORDER=$O RECAP_COALESCE_MS=$C RECAP_RUN=$id ${RECAP_PIN:-} "$HOME/recap-env/bin/ryu-manager" --observe-links \
    --ofp-listen-host 127.0.0.1 src/controller/recap_controller.py \
    > "logs/$id.log" 2>&1 &
  ryu_pid=$!
  sleep 4
  sudo python3 experiments/t3_burst.py --run-id "$id" --failures "$F" --groups "$G" --policy "$POLICY" --spacing-ms "$SP" 2>&1 | grep -v sch_htb
  kill "$ryu_pid" 2>/dev/null
  wait "$ryu_pid" 2>/dev/null
done
sudo mn -c >/dev/null 2>&1
echo "done: results/t3_burst.csv and results/recovery_events.csv"
