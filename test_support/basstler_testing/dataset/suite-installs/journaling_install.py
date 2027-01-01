"""
Stands in for a program installing an environment: names itself on both standard
streams, and writes when it starts and ends into a journal.
"""

from __future__ import annotations

import sys
import time

journal_path, name, seconds = sys.argv[1:]

with open(journal_path, "a", encoding="utf-8") as journal:
    journal.write(f"{name} started\n")
print(f"{name} on standard output", flush=True)
print(f"{name} on standard error", file=sys.stderr, flush=True)
time.sleep(float(seconds))
with open(journal_path, "a", encoding="utf-8") as journal:
    journal.write(f"{name} ended\n")
