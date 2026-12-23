"""
Reads and writes text in another encoding than UTF-8, named or left to the locale.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

page = Path("page.html")
text = page.read_text(encoding="utf-8", errors="replace")
page.write_text(text, encoding="utf-8")
subprocess.run(["git", "log"], errors="replace", encoding="utf-8")
subprocess.run(["git", "log"], text=True, encoding="utf-8", check=True)
