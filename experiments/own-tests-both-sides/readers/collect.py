"""
Copies what the readers wrote and saw into the results: ``python3 collect.py <room> <results>``.

The answers come from the store that was written before a page was shown.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

room, results = Path(sys.argv[1]), Path(sys.argv[2])
for stored in sorted((room / "stored").iterdir()):
    desk, target = room / stored.name, results / stored.name
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stored / "answer.md", target / "answer.md")
    for name in ("task.md", "page.txt", "verdict.json"):
        shutil.copyfile(desk / name, target / name)
    number, _, reader = stored.name.rpartition("-")
    checked = room / f"check-{number}"
    if (checked / reader / "check.json").is_file():
        shutil.copyfile(checked / reader / "check.json", target / "check.json")
        shutil.copyfile(checked / "task.md", target / "check-task.md")
