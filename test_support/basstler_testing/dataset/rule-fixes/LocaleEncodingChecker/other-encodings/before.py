"""
Reads and writes text in the locale encoding, which the calls ask for in other ways.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

page = Path("page.html")
text = page.read_text(encoding=None, errors="replace")
page.write_text(text, encoding=None)
subprocess.run(["git", "log"], errors="replace")
