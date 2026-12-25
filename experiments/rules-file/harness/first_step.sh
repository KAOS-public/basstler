#!/bin/bash
# usage: first_step.sh <work folder>   The five runs of ../first-step/plan.yaml from the committed files, kept one by one.
set -e
here="$(cd "$(dirname "$0")" && pwd)"; top="$(git -C "$here" rev-parse --show-toplevel)"; work="$1"
[ -z "$(git -C "$top" status --porcelain -- experiments)" ] || { echo "commit first"; exit 1; }
mkdir -p "$work/frozen"
git -C "$top" archive HEAD:experiments many-changes/harness one-sentence/{harness,writers} rules-file/{arms,harness,projects} | tar -x -C "$work/frozen"
git -C "$top" rev-parse HEAD > "$work/frozen/COMMIT"
run="$work/frozen/rules-file/harness/run_chain.py"
for project in trial-many-1 trial-many-2 trial-few-1 trial-few-2; do
  python3 "$run" $project stored 1 "$work/runs" > "$work/stored-$project.log" 2>&1 &
done
python3 "$run" trial-many-1 stored-checked 1 "$work/runs" > "$work/stored-checked-trial-many-1.log" 2>&1 &
while [ -n "$(jobs -rp)" ]; do sleep 20; python3 "$here/keep.py" "$work/runs" "$here/../first-step" "$work/frozen/COMMIT" || echo "keeping failed, tried again"; done
python3 "$here/keep.py" "$work/runs" "$here/../first-step" "$work/frozen/COMMIT"
