"""
Reads and writes text in another encoding than UTF-8, named or left to the locale.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

page = Path("page.html")
text = page.read_text(encoding="ascii", errors="replace")
page.write_text(text, encoding=None)
subprocess.run(["git", "log"], errors="replace")
subprocess.run(["git", "log"], text=True, encoding="latin-1", check=True)
