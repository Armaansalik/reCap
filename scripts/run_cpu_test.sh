#!/usr/bin/env bash
# Controller shares CPU core 0 with two busy workers. 5 rounds of every method.
set -eu
cd "$(dirname "$0")/.."
[ -f results/eval.csv ] && [ ! -f results/eval_cpu_limited.csv ] || { echo "check results/eval*.csv"; exit 1; }
mv results/eval.csv results/eval_normal.keep
taskset -c 0 stress-ng --cpu 2 --quiet &
stress=$!
restore() {
  kill $stress 2>/dev/null || true
  [ ! -f results/eval.csv ] || mv results/eval.csv results/eval_cpu_limited.csv
  mv results/eval_normal.keep results/eval.csv
}
trap restore EXIT
trap 'exit 130' INT TERM
RECAP_PIN="taskset -c 0" scripts/run_eval.sh 5
