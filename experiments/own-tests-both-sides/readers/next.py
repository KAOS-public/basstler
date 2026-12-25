"""
Hands a reader the page, and only once its answer from the diff alone is stored.

``python3 next.py <reader>`` with a reader such as ``422-a``.
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

ROOM = Path(__file__).resolve().parent
reader = sys.argv[1]
desk = ROOM / reader
answer = desk / "answer.md"
if not answer.is_file() or len(answer.read_text(encoding="utf-8")) < 200:
    sys.exit("answer.md is not written yet: write it first, then run this again.")
stored = ROOM / "stored" / reader
if not stored.is_dir():
    stored.mkdir(parents=True)
    shutil.copyfile(answer, stored / "answer.md")
    (stored / "stored-at.txt").write_text(
        time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()), encoding="utf-8"
    )
shutil.copyfile(ROOM / "pages" / f"{reader}.txt", desk / "page.txt")
print((ROOM / "second.md").read_text(encoding="utf-8"))
