#!/usr/bin/env bash
# Let one fresh language model without tools judge the cases of one prompt:
# judge.sh <prompt> <answer>. Every prompt is read by a new one.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
prompt="$(realpath "$1")"
answer="$(realpath -m "$2")"
cd "$(mktemp -d)"
env -u GH_TOKEN -u GITHUB_TOKEN claude --print --tools "" --model opus --setting-sources "" \
  --strict-mcp-config --system-prompt "$(cat "$here/reader_instructions.md")" < "$prompt" \
  | sed '/^```/d' | jq -c '{case, verdict, reason}' > "$answer"
