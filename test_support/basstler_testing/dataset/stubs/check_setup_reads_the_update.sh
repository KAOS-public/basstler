#!/bin/bash
# Stands in for check-setup.sh: reports each check named after --only, or one of its own,
# at once, as done where the file SlowUpdate writes is there.
status=needs-setup
[ ! -f "${CLAUDE_PROJECT_DIR:-.}/slow-update.txt" ] || status=ok
[ "$#" -gt 0 ] || set -- --only slow_update
while [ "$#" -gt 0 ]; do
  printf '%s\t%s\tthe update\n' "$2" "${status}"
  shift 2
done
