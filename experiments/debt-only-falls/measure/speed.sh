#!/usr/bin/env bash
# Success number 4: the wall time of the command itself, one held-out pull request after another.
# speed.sh <file of merge commits and numbers>   prints: number seconds exit-status
while read -r commit number; do
    start=$(date +%s.%N)
    .venv/bin/basstler code-rules debt "${commit}^1" "${commit}" > /dev/null 2>&1
    status=$?
    echo "${number} $(echo "$(date +%s.%N) - ${start}" | bc) ${status}"
done < "$1"
