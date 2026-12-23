#!/usr/bin/env bash
# run_changed_tests.sh <checkout with its .venv> <directory of changed trees> <directory of results> <tree>...
# With each tree's changes on the checkout, run the rules suite and every changed test file,
# package by package; then run what failed again without the changes.
set -u
checkout=$1 applied=$2 results=$3
shift 3
for name in $(env | grep -oE '^(CLAUDE|BASSTLER|GITHUB|GH_)[A-Z_0-9]*'); do unset "$name"; done
cd "$checkout" || exit 1
for tree in "$@"; do
  mkdir -p "$results/$tree"
  git checkout -q .
  git -C "$applied/$tree" diff --binary > "$results/$tree/changes.diff"
  git apply --whitespace=nowarn "$results/$tree/changes.diff" || { echo "$tree does not apply"; continue; }
  for package in $( (echo rules; git diff --name-only | sed -nE 's#^packages/([^/]+)/tests/.*#\1#p') | sort -u); do
    files="packages/$package/tests"
    [ "$package" = rules ] || files=$(git diff --name-only | grep -E "^packages/$package/tests/.*/?test_[^/]*\.py$")
    [ -n "$files" ] || continue
    .venv/bin/python -m pytest $files -q -n 2 -p no:cacheprovider --junitxml="$results/$tree/$package.xml" > "$results/$tree/$package.log" 2>&1
    echo "$tree $package: $(tail -n 1 "$results/$tree/$package.log")"
  done
  git checkout -q .
  for package in $(cd "$results/$tree" && grep -lE '^(FAILED|ERROR) ' ./*.log 2> /dev/null | sed 's#^\./##; s#\.log$##' | grep -v without); do
    failed=$(grep -E '^(FAILED|ERROR) ' "$results/$tree/$package.log" | awk '{print $2}' | sort -u)
    .venv/bin/python -m pytest $failed -q -n 2 -p no:cacheprovider --junitxml="$results/$tree/$package-without.xml" > "$results/$tree/$package-without.log" 2>&1
    echo "$tree $package without the changes: $(tail -n 1 "$results/$tree/$package-without.log")"
  done
done
echo FINISHED
