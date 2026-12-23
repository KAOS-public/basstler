"""
Builds file URLs by putting a path, turned into text, after ``file://``.
"""

from __future__ import annotations

from pathlib import Path

root = Path("root").resolve()
pages = "pages"
added = "file://" + str(root)
page_added = "file://" + root.as_posix() + "/page.html"
interpolated = f"file://{(root / pages).as_posix()}"
wrapped = ("file://" + str(root)).lower()
