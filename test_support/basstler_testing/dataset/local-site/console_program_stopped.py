"""
A console program that ends as Ctrl+C in its console ends it on as many runs as its
second argument names, then succeeds, leaving a file for each run in the directory its
first argument names.
"""

from __future__ import annotations

import sys
from pathlib import Path

run_records = Path(sys.argv[1])
stopped_runs = int(sys.argv[2])
earlier_runs = len(list(run_records.iterdir()))
(run_records / f"run-{earlier_runs + 1}").touch()
if earlier_runs >= stopped_runs:
    sys.exit(0)
raise KeyboardInterrupt
