#!/bin/bash
# Stands in for check-setup.sh: reports at once whether the file SlowUpdate writes is there.
if [ -f "${CLAUDE_PROJECT_DIR:-.}/slow-update.txt" ]; then
  printf 'slow_update\tok\twritten\n'
else
  printf 'slow_update\tneeds-setup\tnot written yet\n'
fi
