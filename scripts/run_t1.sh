#!/usr/bin/env bash
# Usage: scripts/run_t1.sh [runs]
set -u
cd "$(dirname "$0")/.."
RUNS=${1:-5}
mkdir -p logs
for i in $(seq 1 "$RUNS"); do
  id=$(printf 't1-%03d' "$i")
  sudo mn -c >/dev/null 2>&1
  RECAP_RUN=$id "$HOME/recap-env/bin/ryu-manager" --observe-links \
    --ofp-listen-host 127.0.0.1 src/controller/baseline_controller.py \
    > "logs/$id.log" 2>&1 &
  ryu_pid=$!
  sleep 4
  sudo -E python3 experiments/t1_single_failure.py --run-id "$id" 2>&1 | grep -v sch_htb
  kill "$ryu_pid" 2>/dev/null
  wait "$ryu_pid" 2>/dev/null
done
sudo mn -c >/dev/null 2>&1
echo "done: see results/t1_outage.csv and results/baseline_events.csv"
