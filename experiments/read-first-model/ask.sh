#!/usr/bin/env bash
# Ask one fresh language model without tools one question: ask.sh <instructions> <prompt> <answer>.
# An answer that is there already is kept, so no question is asked twice.
set -euo pipefail
instructions="$(cat "$1")"
prompt="$(realpath "$2")"
answer="$(realpath -m "$3")"
[ ! -s "$answer" ] || exit 0
cd "$(mktemp -d)"
env -u GH_TOKEN -u GITHUB_TOKEN claude --print --tools "" --model opus --setting-sources "" \
  --strict-mcp-config --system-prompt "$instructions" < "$prompt" > "$answer.unfinished"
mv "$answer.unfinished" "$answer"
