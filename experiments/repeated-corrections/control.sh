#!/usr/bin/env bash
# Plant three corrections in a scratch repository and count them:
# control.sh <empty directory> <python>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$1"
git init -q -b main scratch
git -C scratch commit -q --allow-empty -m "Start"

# land <number> <file> <added code> <corrected code>
land() {
  git -C scratch switch -q -c "branch-$1"
  printf '%s\n' "$3" > "scratch/$2"
  git -C scratch add . && git -C scratch commit -q -m "Add $2"
  printf '%s\n' "$4" > "scratch/$2"
  git -C scratch commit -q -a -m "Correct $2"
  git -C scratch switch -q main
  git -C scratch merge -q --no-ff -m "Merge pull request #$1 from branch-$1" "branch-$1"
}

land 1 source.py 'text = str(path)' 'text = path.as_posix()'
land 2 repeating.py 'label = str(folder)' 'label = folder.as_posix()'
land 3 alike.py 'label = str(folder)' 'label = folder.as_uri()'
land 4 mass.py "$(printf 'a%s = str(b)\n' {1..21})" "$(printf 'a%s = b.as_posix()\n' {1..21})"

"$2" "$here/collect.py" scratch main corrections.jsonl
"$2" "$here/count.py" scratch main corrections.jsonl .
