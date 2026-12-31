#!/usr/bin/env bash
# Usage: scripts/run_t3.sh FAILURES GROUPS_PER_SERVICE [RUNS]
#   e.g. RECAP_COALESCE_MS=50 RECAP_ORDER=rbps RECAP_BATCH_FLOWS=40 \
#          scripts/run_t3.sh 5 200 10
# Optional environment variables:
#   RECAP_COALESCE_MS   0 = react to every failure, >0 = group failures
#   RECAP_ORDER         fifo | priority | rbps (priority plus aging)
#   RECAP_BATCH_FLOWS   0 = send everything at once, >0 = flows per batch
#   RECAP_TARGET_MS     >0 = size batches from measured speed
#   RECAP_MAX_WAIT_MS   rbps: a flow waiting this long is served first
#   SPACING_MS          pause between link failures (staggered failures)
#   NETEM_DELAY_MS      delay on the controller channel (test T8)
#   CPU_LIMIT_PCT       cap controller CPU (test T4; sudo apt install cpulimit)
set -u
cd "$(dirname "$0")/.."
F=${1:?failures: 1, 2 or 5}
G=${2:?groups per service}
RUNS=${3:-3}
mkdir -p logs
C=${RECAP_COALESCE_MS:-0}
O=${RECAP_ORDER:-fifo}
B=${RECAP_BATCH_FLOWS:-0}
T=${RECAP_TARGET_MS:-0}
S=${SPACING_MS:-0}
N=${NETEM_DELAY_MS:-0}
L=${CPU_LIMIT_PCT:-0}
POLICY=baseline_a
[ "$C" -gt 0 ] && POLICY="coalesce_${C}ms"
[ "$O" != fifo ] && POLICY="${O}_${C}ms"
[ "$B" -gt 0 ] && POLICY="${POLICY}_b${B}"
[ "$T" -gt 0 ] && POLICY="${POLICY}_t${T}"
[ "$S" -gt 0 ] && POLICY="${POLICY}_s${S}"
[ "$N" -gt 0 ] && POLICY="${POLICY}_n${N}"
[ "$L" -gt 0 ] && POLICY="${POLICY}_cpu${L}"
for i in $(seq 1 "$RUNS"); do
  id="t3-f${F}-g${G}-${POLICY}-${i}"
  sudo mn -c >/dev/null 2>&1
  [ "$N" -gt 0 ] && sudo tc qdisc replace dev lo root netem delay "${N}ms"
  RECAP_ORDER=$O RECAP_COALESCE_MS=$C RECAP_RUN=$id "$HOME/recap-env/bin/ryu-manager" --observe-links \
    --ofp-listen-host 127.0.0.1 src/controller/baseline_controller.py \
    > "logs/$id.log" 2>&1 &
  ryu_pid=$!
  [ "$L" -gt 0 ] && cpulimit -l "$L" -p "$ryu_pid" -b >/dev/null 2>&1
  sleep 4
  sudo python3 experiments/t3_burst.py --run-id "$id" --failures "$F" --groups "$G" --policy "$POLICY" --spacing-ms "$S" 2>&1 | grep -v sch_htb
  kill "$ryu_pid" 2>/dev/null
  wait "$ryu_pid" 2>/dev/null
  [ "$N" -gt 0 ] && sudo tc qdisc del dev lo root 2>/dev/null
done
sudo mn -c >/dev/null 2>&1
echo "done: results/t3_burst.csv, results/episodes.csv, results/recovery_events_v3.csv"
