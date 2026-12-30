"""
Reads and writes text through a path built where the call is made.
"""

from __future__ import annotations

from pathlib import Path

directory = Path("site")
(directory / "page.html").write_text("→", encoding="utf-8")
text = (directory / "page.html").read_text(encoding="utf-8")
