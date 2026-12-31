#!/usr/bin/env bash
# Repeat runs: CPU-limited (60), workload sizes (60), staggered check (15).
# A part whose result file already exists is skipped, so it is safe to rerun.
set -u
cd "$(dirname "$0")/.."
ROUNDS=${ROUNDS:-10}
CSV=results/t3_burst.csv
KEEP=results/t3_burst.keep
[ ! -f "$KEEP" ] || { echo "$KEEP exists: move it back to $CSV first"; exit 1; }
command -v stress-ng >/dev/null || { echo "install stress-ng first"; exit 1; }
sudo -v || exit 1

GOV=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
old_gov=$(cat "$GOV" 2>/dev/null || true)
set_gov() {
  echo "$1" | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor >/dev/null
}
stress=""
part=""
cleanup() {
  [ -z "$stress" ] || kill "$stress" 2>/dev/null
  # an unfinished part is kept aside so that it is run again next time
  [ -z "$part" ] || [ ! -f "$CSV" ] || mv "$CSV" "results/$part.partial"
  [ ! -f "$KEEP" ] || mv "$KEEP" "$CSV"
  [ -z "$old_gov" ] || set_gov "$old_gov"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

[ ! -f "$CSV" ] || mv "$CSV" "$KEEP"
if [ -n "$old_gov" ]; then
  set_gov performance
  echo "CPU governor: performance (was $old_gov)"
else
  echo "warning: cannot fix the CPU speed on this machine"
fi

finish() {
  [ ! -f "$CSV" ] || mv "$CSV" "results/$part.csv"
  part=""
}

if [ ! -f results/cpu_repeat.csv ]; then
  part=cpu_repeat
  taskset -c 0 stress-ng --cpu 2 --quiet &
  stress=$!
  for r in $(seq 1 "$ROUNDS"); do
    echo "=== CPU-limited, round $r ==="
    RECAP_PIN="taskset -c 0" RECAP_COALESCE_MS=0 scripts/run_t3.sh 5 200 1
    RECAP_PIN="taskset -c 0" RECAP_COALESCE_MS=50 scripts/run_t3.sh 5 200 1
    RECAP_PIN="taskset -c 0" RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh 5 200 1
    for s in fifo fixed rbps; do
      RECAP_PIN="taskset -c 0" RECAP_COALESCE_MS=50 RECAP_SCHED=$s scripts/run_t3.sh 5 200 1
    done
  done
  kill "$stress" 2>/dev/null
  stress=""
  finish
fi

if [ ! -f results/sizes_repeat.csv ]; then
  part=sizes_repeat
  for r in $(seq 1 "$ROUNDS"); do
    for g in 50 400; do
      echo "=== workload $g per class, round $r ==="
      RECAP_COALESCE_MS=0 scripts/run_t3.sh 5 $g 1
      RECAP_COALESCE_MS=50 scripts/run_t3.sh 5 $g 1
      RECAP_COALESCE_MS=50 RECAP_ORDER=priority scripts/run_t3.sh 5 $g 1
    done
  done
  finish
fi

if [ ! -f results/staggered_check.csv ]; then
  part=staggered_check
  for r in 1 2 3 4 5; do
    echo "=== staggered check, round $r ==="
    export SPACING_MS=100 RECAP_COALESCE_MS=50
    RECAP_ORDER=priority scripts/run_t3.sh 5 200 1
    RECAP_SCHED=fifo scripts/run_t3.sh 5 200 1
    RECAP_SCHED=fixed scripts/run_t3.sh 5 200 1
    unset SPACING_MS RECAP_COALESCE_MS
  done
  finish
fi

for f in cpu_repeat sizes_repeat staggered_check; do
  echo
  echo "##### $f"
  python3 scripts/summarize.py "results/$f.csv"
done
