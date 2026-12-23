"""
Builds file URLs by putting a path after ``file://`` as it is made absolute.
"""

from __future__ import annotations

from pathlib import Path

pages = Path("pages")
page = "page.html"
resolved = pages.resolve().as_uri()
with_root = pages.resolve().as_uri()
absolute = Path("pages").absolute().as_uri()
joined = (pages.resolve() / page).as_uri()
