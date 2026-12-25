#!/bin/bash
# usage: second_step.sh <work folder>   The eight runs of ../second-step/plan.yaml from the committed files, plain first, kept one by one.
set -e
here="$(cd "$(dirname "$0")" && pwd)"; top="$(git -C "$here" rev-parse --show-toplevel)"; work="$1"
[ -z "$(git -C "$top" status --porcelain -- experiments)" ] || { echo "commit first"; exit 1; }
[ "$(git -C "$top" rev-parse HEAD)" = "$(git -C "$top" ls-remote origin refs/heads/experiment/many-changes | cut -f1)" ] || { echo "push first"; exit 1; }
[ ! -e "$work" ] || { echo "the work folder must be new, it holds the purse"; exit 1; }
mkdir -p "$work/frozen"
git -C "$top" archive HEAD:experiments many-changes/harness one-sentence/{harness,writers} rules-file/{arms,harness,projects} | tar -x -C "$work/frozen"
git -C "$top" rev-parse HEAD > "$work/frozen/COMMIT"
claude --version > "$work/version"
keep() { python3 "$here/keep.py" "$work/runs" "$here/../second-step" "$work/frozen/COMMIT"; }
for way in plain told-file; do
  for project in trial-many-1 trial-many-2 trial-few-1 trial-few-2; do
    python3 "$work/frozen/rules-file/harness/run_chain.py" $project $way 1 "$work/runs" > "$work/$way-$project.log" 2>&1 &
  done
  while [ -n "$(jobs -rp)" ]; do sleep 20; keep || echo "keeping failed, tried again"; done
  keep
done
claude --version >> "$work/version"
