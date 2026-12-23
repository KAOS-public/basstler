"""
Reads and writes text through a path, passing the encoding by position.
"""

from __future__ import annotations

from pathlib import Path

page = Path("page.html")
page.write_text("→", "utf-8")
text = page.read_text("utf-8")
