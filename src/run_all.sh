#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
for entry in */collect.py; do
  python3 -B "$entry" "$@"
done
