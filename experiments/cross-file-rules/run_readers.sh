#!/bin/bash
# run_readers.sh <packets> <out>: one fresh reader per rule and repository, and a second one for the first ten hits
P=$(realpath "$1"); O=$(realpath "$2"); HERE=$(dirname "$(realpath "$0")"); EMPTY=$(mktemp -d); cd "$EMPTY"
declare -A PROJECT=(
  [basstler]="basstler, a developer tool: commands and hooks that plan, check and maintain pull requests. Its code is used by itself and by its own packages."
  [litestar]="litestar, a web framework published as a library for others to build on.")
ask() { # repository rule reader
  if [ "$3" = 2 ]; then awk '/^=== HIT 11 ===$/{exit} {print}' "$P/$1/$2.txt"; else cat "$P/$1/$2.txt"; fi > "packet-$1-$2-$3"
  python3 - "$HERE" "$P/rules.json" "$2" "${PROJECT[$1]}" "packet-$1-$2-$3" > "prompt-$1-$2-$3" <<'PY'
import json, sys
from pathlib import Path
here, rules, rule, project, packet = sys.argv[1:]
text = Path(here, "reader-instructions.txt").read_text(encoding="utf-8")
text = text.replace("{project}", project).replace("{rule}", json.loads(Path(rules).read_text())[rule])
print(text + "\n" + Path(packet).read_text(encoding="utf-8"))
PY
  mkdir -p "$O/$1"
  claude -p --tools "" --setting-sources "" --strict-mcp-config --disable-slash-commands --no-session-persistence \
    --system-prompt "You are an experienced Python reviewer." < "prompt-$1-$2-$3" > "$O/$1/$2.reader$3.jsonl" 2> "err-$1-$2-$3"
  echo "$1 $2 reader $3: exit $? $(grep -c '"answer"' "$O/$1/$2.reader$3.jsonl") answers"
}
for reader in 1 2; do for rule in repeated-field positional-call repeated-body unused-method; do
  ask basstler $rule $reader & ask litestar $rule $reader & wait
done; done
