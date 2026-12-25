#!/usr/bin/env bash
# Print for each drawn correction whether the longest old line stood in a Python file of main before the merge:
# own_lines.sh <sample.json> <pool.jsonl>, then the freezings of a dataclass among all self-corrections
jq -r '.[] | [.name, .merge, ([.excerpt | split("\n")[] | select(startswith("-")) | .[1:]] | max_by(length))] | @tsv' "$1" |
  while IFS=$'\t' read -r name merge line; do
    git grep -qF -e "$(printf '%b' "$line" | sed 's/^ *//')" "$merge^1" -- ':(top)*.py' && echo "$name on-main" || echo "$name own"
  done
jq -r 'select(.same_change_count <= 20) | select(.excerpt | test("\n\\+@dataclass\\([^\n]*frozen=True"))
  | select(.excerpt | test("\n-@dataclass(?![^\n]*frozen)")) | "freezes a dataclass: #\(.number) \(.commit[:9]) \(.path)"' "$2"
