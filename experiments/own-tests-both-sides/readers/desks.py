"""
Lays out the desk of the checking reader of each pull request both readers are finished with.

``python3 desks.py <room> <number> ...``
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
room = Path(sys.argv[1])
commits = json.loads((HERE.parent / "held-out.json").read_text(encoding="utf-8"))
for number in sys.argv[2:]:
    head = commits["merge_commits"][number]
    desk = room / f"check-{number}"
    for reader in "ab":
        (desk / reader).mkdir(parents=True, exist_ok=True)
        for name in ("page.txt", "verdict.json"):
            shutil.copyfile(room / f"{number}-{reader}" / name, desk / reader / name)
        stored = room / "stored" / f"{number}-{reader}" / "answer.md"
        shutil.copyfile(stored, desk / reader / "answer.md")
    for name in ("description.md", "change.diff"):
        shutil.copyfile(room / f"{number}-a" / name, desk / name)
    task = (HERE / "check.md").read_text(encoding="utf-8")
    for word, value in (
        ("NUMBER", number),
        ("CLONE", (room / "repository").as_posix()),
        ("HEAD:", f"{head}:"),
        ("BASE:", f"{head}^1:"),
    ):
        task = task.replace(word, value)
    (desk / "task.md").write_text(task, encoding="utf-8")
