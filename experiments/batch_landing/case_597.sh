#!/usr/bin/env bash
# Merges the 17 pull requests of the real batch 597 as `land batch` would, and compares the
# tree with the one that landed. No test is run and nothing is written to GitHub.
#
# Usage: case_597.sh <a bare clone holding refs/pull/*/head, commit 30a3c5dad, and main at f5622eafe>
# Run it from a clone of the repository, with its environment first on PATH.
set -euo pipefail
hub="$(realpath "$1")"
landed=30a3c5dad
head_563=0fb2feffd

git fetch --quiet "$hub" "$(git -C "$hub" rev-parse "$landed^{commit}")"
status=0
python -m basstler land batch 555 556 557 558 562 563 564 565 566 567 568 571 572 574 575 576 577 \
  --remote "$hub" --command true || status=$?
echo "exit $status"
record="$(git rev-parse --git-common-dir)/basstler/landing-record.json"
ours="$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["result"]["object_hash"])' "$record")"

echo "== from this tree to the landed one"
git diff --stat "$ours" "$landed"
echo "== the same after merging 563 as well, its conflict left as git writes it"
with_563="$(git merge-tree --write-tree --name-only "$ours" "$head_563" | head -1 || true)"
git diff "$with_563" "$landed"
