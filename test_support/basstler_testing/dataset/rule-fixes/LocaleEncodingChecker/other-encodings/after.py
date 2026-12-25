"""
Reads and writes text in the locale encoding, which the calls ask for in other ways.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

page = Path("page.html")
text = page.read_text(encoding="utf-8", errors="replace")
page.write_text(text, encoding="utf-8")
subprocess.run(["git", "log"], errors="replace", encoding="utf-8")
