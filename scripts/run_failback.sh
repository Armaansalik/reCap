#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
mkdir -p logs
sudo mn -c >/dev/null 2>&1
RECAP_RUN=failback RECAP_COALESCE_MS=50 RECAP_ORDER=priority \
  "$HOME/recap-env/bin/ryu-manager" --observe-links --ofp-listen-host 127.0.0.1 \
  src/controller/baseline_controller.py > logs/failback.log 2>&1 &
ryu=$!
sleep 4
sudo python3 experiments/t4_failback.py 2>&1 | grep -v sch_htb
kill $ryu 2>/dev/null
wait $ryu 2>/dev/null
grep -i "failback" logs/failback.log || echo "controller moved no flows"
sudo mn -c >/dev/null 2>&1
