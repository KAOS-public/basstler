"""
Reads and writes text in another encoding than UTF-8, named or left to the locale.
"""

from __future__ import annotations

import gzip
import subprocess
from pathlib import Path

page = Path("page.html")
chosen_encoding = "utf-8"
chosen_mode = "rb"
page.read_text(encoding="ascii")  # violation
page.write_text("→", encoding=None)  # violation
open(page, encoding="cp1252")  # violation
page.open("w", encoding="locale")  # violation
page.open(errors="replace")  # violation
page.open(newline="")  # violation
page.open(buffering=1)  # violation
subprocess.run(["git", "log"], encoding="latin-1")  # violation
subprocess.run(["git", "log"], errors="replace")  # violation
subprocess.Popen(["git", "log"], universal_newlines=True)  # violation

page.read_text(encoding="UTF8")
page.read_text(encoding="utf-8-sig")
page.read_text(encoding="U8")
page.read_text(encoding="utf")
page.read_text(encoding="cp65001")
page.read_text(encoding=chosen_encoding)
subprocess.run(["git", "log"], encoding="utf-8", errors="replace")
subprocess.run(["git", "log"], encoding=None, errors=None)
subprocess.run(["git", "log"], errors=None)
subprocess.check_output(["git", "log"]).decode("utf-8", errors="replace")
subprocess.run(["git", "log"]).stdout.decode(errors="ignore")
gzip.open("notes.gz", "rt", encoding=None)  # violation
gzip.open("notes.gz", "rt", encoding="utf8")
gzip.open("notes.gz", encoding=None)
gzip.open("notes.gz", "rb", encoding=None)
gzip.open("notes.gz", chosen_mode, encoding=None)
