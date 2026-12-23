#!/usr/bin/env bash
# Merges the pull requests of a batch somebody landed by hand as `land batch` would, and
# compares the tree with the one that landed. No test is run and nothing is written to GitHub.
#
# Usage: landed_batch.sh <a bare clone whose main is the one before it, holding
#   refs/pull/*/head> <the landed merge commit> <pull request number>...
# Run it from a clone of the repository, with its environment first on PATH.
set -euo pipefail
hub="$(realpath "$1")"
landed="$2"
shift 2

git fetch --quiet "$hub" "$(git -C "$hub" rev-parse "$landed^{commit}")"
status=0
python -m basstler land batch "$@" --remote "$hub" --command true || status=$?
echo "exit $status"
# 3 says some were left out; anything else but 0 left no batch to compare.
[ "$status" -eq 0 ] || [ "$status" -eq 3 ] || exit "$status"
record="$(git rev-parse --git-common-dir)/basstler/landing-record.json"
read -r ours left_out < <(python - "$record" <<'EOF'
import json, sys
record = json.load(open(sys.argv[1]))
print(record["result"]["object_hash"], *(one["head"]["object_hash"] for one in record["conflicting"]))
EOF
)

echo "== from this tree to the landed one"
git diff --stat "$ours" "$landed"
for head in $left_out; do
  echo "== the same after merging the one left out, its conflict left as git writes it"
  merged="$(git merge-tree --write-tree --name-only "$ours" "$head" | head -1 || true)"
  git diff "$merged" "$landed"
done
