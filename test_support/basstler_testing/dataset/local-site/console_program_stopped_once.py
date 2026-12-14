"""
A console program that ends as Ctrl+C in its console ends it the first time it runs, and
succeeds every later time, the file its first argument names recording the first run.
"""

from __future__ import annotations

import sys
from pathlib import Path

first_run_record = Path(sys.argv[1])
if first_run_record.exists():
    sys.exit(0)
first_run_record.touch()
raise KeyboardInterrupt
