#!/bin/bash
# usage: freeze.sh <target folder>   Copies the experiment as committed to a folder of its own, so that later edits cannot reach a run.
set -e
top=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
mkdir -p "$1"
git -C "$top" archive HEAD:experiments/many-changes | tar -x -C "$1"
git -C "$top" rev-parse HEAD > "$1/COMMIT"
