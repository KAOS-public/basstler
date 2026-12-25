#!/usr/bin/env bash
# Let one fresh language model check sentences in the code, with tools that only read:
# check.sh <folder with the code> <prompt> <answer>. The answer keeps only its JSON lines.
set -euo pipefail
instructions="$(cat "$(dirname "$0")/checking_instructions.md")"
prompt="$(realpath "$2")"
answer="$(realpath -m "$3")"
[ ! -s "$answer" ] || exit 0
cd "$1"
env -u GH_TOKEN -u GITHUB_TOKEN claude --print --tools "Read,Grep,Glob" --allowedTools "Read,Grep,Glob" \
  --model opus --setting-sources "" --strict-mcp-config --system-prompt "$instructions" \
  < "$prompt" > "$answer.unfinished"
mv "$answer.unfinished" "$answer"
