#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
shopt -s nullglob
entries=("$src"/*/collect.py)
if (( ${#entries[@]} == 0 )); then
  echo "No collectors found in $src" >&2
  exit 1
fi
case ${1:-} in
  --test)
    # Run a single dataset's offline sample, never the full collection.
    sample=${entries[0]}
    if (( $# == 2 )); then
      sample="$src/$2/collect.py"
      if [[ $2 == */* || ! -f $sample ]]; then
        echo "Unknown dataset: $2" >&2
        exit 2
      fi
    elif (( $# > 2 )); then
      echo "Usage: $0 --test [dataset]" >&2
      exit 2
    fi
    exec python3 -B "$sample" --test
    ;;
  -h|--help)
    echo "Usage: $0 [--test [dataset]]"
    echo "Run all collectors by default. --test runs one offline sample."
    exit 0
    ;;
esac
for entry in "${entries[@]}"; do
  python3 -B "$entry" "$@"
done
