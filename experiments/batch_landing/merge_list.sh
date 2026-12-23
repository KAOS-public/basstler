#!/usr/bin/env bash
# Merges pull requests one after another without a checkout, names the files of each one
# that conflicts, which is left out, and prints the tree of the rest.
#
# Usage, in a bare clone holding refs/pull/*/head: merge_list.sh <base> <number>...
set -euo pipefail
tip="$1"
shift
for number in "$@"; do
  head="refs/pull/$number/head"
  if merged="$(git merge-tree --write-tree --name-only --no-messages "$tip" "$head")"; then
    tip="$(git commit-tree "$merged" -p "$tip" -p "$head" -m "Merge #$number")"
  else
    echo "#$number conflicts in $(tail -n +2 <<< "$merged" | paste -sd ' ')"
  fi
done
git rev-parse "$tip^{tree}"
