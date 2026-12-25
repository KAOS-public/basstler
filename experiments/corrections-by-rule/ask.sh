#!/usr/bin/env bash
# Let one fresh language model without tools answer every prompt in a folder that has no answer yet:
# ask.sh <system prompt> <folder with *_prompt.md> <folder of the answers>
set -euo pipefail
mkdir -p "$3"
system="$(realpath "$1")" folder="$(realpath "$2")" answers="$(realpath "$3")"
cd "$(mktemp -d)"
export system answers
find "$folder" -name '*_prompt.md' | sort | xargs -P 4 -I{} bash -c '
  answer="$answers/$(basename "${1%_prompt.md}")_answer.txt"
  [ -s "$answer" ] || env -u GH_TOKEN -u GITHUB_TOKEN claude --print --tools "" --model opus --setting-sources "" \
    --strict-mcp-config --system-prompt "$(cat "$system")" < "$1" > "$answer"' _ {}
