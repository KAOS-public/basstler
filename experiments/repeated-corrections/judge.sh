#!/usr/bin/env bash
# Let one fresh language model without tools judge the most repeated shapes in an order of its own:
# judge.sh <judge's number, which seeds the order> <model> <output directory>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
output="$(cd "$3" && pwd)"
shapes="$here/results/most_repeated.json"
order="$(jq -r 'keys[]' "$shapes" | shuf --random-source=<(yes "judge $1") | jq -sc .)"
prompt="$(jq -r --argjson order "$order" '
  [. as $shapes | $order | to_entries[] | $shapes[.value] as $shape |
    "## Rewrite \(.key + 1)\n\nPattern: `\($shape.shape)`\n\n" +
    ([$shape.examples[] | "```\nbefore: \(.old_statement)\nafter:  \(.new_statement)\n```"] | join("\n\n"))
  ] | join("\n\n")' "$shapes")"
cd "$(mktemp -d)"
answer="$(env -u GH_TOKEN -u GITHUB_TOKEN claude --print --tools "" --model "$2" --setting-sources "" \
  --strict-mcp-config --system-prompt "$(cat "$here/judge_instructions.md")" <<< "$prompt")"
jq --argjson order "$order" --slurpfile shapes "$shapes" '
  map({shape: $shapes[0][$order[.number - 1]].shape, better, reason, place: $order[.number - 1]})
  | sort_by(.place) | map(del(.place))' <<< "$(sed '/^```/d' <<< "$answer")" > "$output/judge_$1.json"
printf '%s\n' "$prompt" > "$output/judge_$1_prompt.md"
