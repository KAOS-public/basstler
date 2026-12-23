#!/bin/bash
# Check every statement of a project with its own tests and with generated inputs, then write the result into it.
# usage: check_all.sh PROJECT PYTHON SNAPSHOT WORK
set -u
here=$(cd "$(dirname "$0")" && pwd); project=$1; python=$2; snapshot=$3; work=$4
for v in $(env | grep -o '^BASSTLER_[A-Z_]*'); do unset "$v"; done
file=$here/../statements/$project.json; checks=$here/../statements/checks; mkdir -p "$checks" "$work"; rm -f "$checks/$project"-*.json
roots=$([ "$project" = basstler ] && (cd "$snapshot" && ls -d packages/*/src/ | paste -sd,) || echo "")
"$here/run_generated.sh" "$python" "$file" "$snapshot" "$roots" "$work" 4 &
export STATEMENTS=$file STATED_ROOT=$snapshot PYTHONPATH=$here
cd "$snapshot" || exit 1
if [ "$project" = pypdf ]; then
  CHECK_OUTPUT=$checks/pypdf-tests.json "$python" -m pytest tests -p statement_checker -m "not enable_socket and not external and not samples" -q --timeout 60 -p no:cacheprovider 2>&1 | tail -4
else
  for part in packages/*/; do part=$(basename "$part")
    (CHECK_OUTPUT=$checks/basstler-tests-$part.json timeout 280 "$python" -m pytest "packages/$part/tests" -p statement_checker -q -p no:cacheprovider 2>&1 | tail -3 | sed "s/^/$part: /") &
    while [ "$(jobs -rp | wc -l)" -ge 5 ]; do sleep 0.3; done
  done
fi
wait
cp "$work"/generated-*.json "$checks/" && (cd "$checks" && for f in generated-*.json; do mv "$f" "$project-$f"; done)
"$python" "$here/merge_checks.py" "$file" "$checks/$project"-*.json
