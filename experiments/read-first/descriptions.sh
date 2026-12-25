#!/usr/bin/env bash
# Write what the authors of the merged pull requests wrote about them, one object a line:
# descriptions.sh <output>. Titles, descriptions, branches and labels only.
set -euo pipefail
for page in $(seq 8); do
  gh api "repos/KAOS-public/basstler/pulls?state=closed&per_page=100&page=$page" --jq '
    .[] | select(.merged_at) | {number, title, body: (.body // ""), branch: .head.ref, labels: [.labels[].name]} | @json'
done > "$1"
