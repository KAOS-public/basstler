#!/bin/bash
# usage: whole.sh <work folder> <project...>   One session per program with all requests at once, paid from the same purse.
set -e
here="$(cd "$(dirname "$0")" && pwd)"; top="$(git -C "$here" rev-parse --show-toplevel)"; work="$1"; shift
rm -rf "$work/frozen-whole"; mkdir -p "$work/frozen-whole"
git -C "$top" archive HEAD:experiments many-changes/harness one-sentence/{harness,writers} rules-file/{arms,harness,projects} | tar -x -C "$work/frozen-whole"
for project in "$@"; do
  python3 "$work/frozen-whole/rules-file/harness/run_chain.py" "$project" plain whole "$work/runs" --whole > "$work/whole-$project.log" 2>&1 &
done
wait; cat "$work"/whole-*.log
