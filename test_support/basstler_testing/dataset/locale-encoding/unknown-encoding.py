"""
Reads and writes text where adding an encoding may give other text, or fail.
"""

from __future__ import annotations

import gzip
import subprocess
from bz2 import open as open_compressed
from pathlib import Path

page = Path("page.html")
options = {"encoding": "utf-8"}
arguments = ("r", -1, "utf-8")
mode = "rb"
errors = None
page.read_text(encoding="utf-16")  # violation
page.write_text("→", encoding="ascii")  # violation
open(page, encoding="cp1252")  # violation
page.open("w", encoding="locale")  # violation
subprocess.run(["git", "log"], encoding="latin-1")  # violation
subprocess.run(["git", "log"], text=True, encoding="latin-1")  # violation
open(page, **options)  # violation
open(page, *arguments)  # violation
page.read_text(**options)  # violation
subprocess.run(["git", "log"], text=True, **options)  # violation
gzip.open("notes.gz", "rt", encoding="latin-1")  # violation
open_compressed("notes.bz2", mode="wt", encoding="ascii")  # violation
open(page, mode, encoding=None)  # violation
page.open("r" if options else "rb", encoding=None)  # violation
subprocess.run(["git", "log"], errors=errors)  # violation
subprocess.run(["git", "log"], errors="replace" if errors else None)  # violation
