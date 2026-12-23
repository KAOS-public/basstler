#!/bin/bash
# usage: recheck.sh <collected run folder> [first step]
# Runs the hidden scenarios again on every saved step of a copy of the run and says for each step whether the numbers are the same.
set -e
run=$(realpath "$1"); name=$(basename "$run"); copy=$(mktemp -d)/$name
mkdir "$copy"; cp -r "$run/record" "$copy/record"
git clone -q "$run/program.bundle" "$copy/program"
python3 "$(dirname "$0")/rescore.py" "$copy" "${name%%-*}" "${2:-1}"
