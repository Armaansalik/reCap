#!/usr/bin/env bash
set -e
cd "$(git rev-parse --show-toplevel)"
git add -A
git commit -m "${1:-checkpoint $(date '+%F %H:%M')}" || true
git push -u origin main
