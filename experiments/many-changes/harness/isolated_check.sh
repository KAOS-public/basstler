#!/bin/bash
# usage: isolated_check.sh <program folder> <experiment folder> <project> <step>
# Runs the hidden scenarios on a copy, so that a program's own files cannot change the run.
set -e
copy=$(mktemp -d); trap 'rm -rf "$copy"' EXIT
cp -r "$1/." "$copy"
PYTHONDONTWRITEBYTECODE=1 python3 "$2/harness/scenarios.py" "$2/projects/$3" "$copy" "$4"
