"""
Builds file URLs by putting a path, turned into text, after ``file://``.
"""

from __future__ import annotations

from pathlib import Path

root = Path("root").resolve()
pages = "pages"
added = root.as_uri()
page_added = root.as_uri() + "/page.html"
interpolated = (root / pages).as_uri()
wrapped = root.as_uri().lower()
