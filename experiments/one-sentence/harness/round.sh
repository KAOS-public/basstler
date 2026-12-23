#!/bin/bash
# usage: round.sh <repeat> <work folder>   One whole round from the files that round 1 used (commit 30cf2a14), kept run by run.
set -e
here="$(cd "$(dirname "$0")" && pwd)"; top="$(git -C "$here" rev-parse --show-toplevel)"; start=30cf2a14241fd9e17f6424e1fa973460fbfd23e2
mkdir -p "$2/frozen" "$2/runs"
git -C "$top" archive $start:experiments many-changes/harness one-sentence/{arms,harness,projects} | tar -x -C "$2/frozen"
echo $start > "$2/frozen/one-sentence/COMMIT"
bash "$2/frozen/one-sentence/harness/drive.sh" "$2/frozen/one-sentence" "$2/runs" "$1" &
sleep 120
"$here/keep_finished.sh" "$2/runs" "$here/../results/round-$1" "$1" 18
wait
