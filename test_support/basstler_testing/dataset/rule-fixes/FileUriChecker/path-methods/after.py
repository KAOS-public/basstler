"""
Builds file URLs by putting a path another path gives after ``file://``.
"""

from __future__ import annotations

from pathlib import Path

pages = Path("pages")
root = Path("root").resolve()
suffix = ".html"
resolved = pages.resolve().as_uri()
absolute = Path("pages").absolute().as_uri()
renamed = root.with_name("pages").as_uri()
page = (root / pages).with_suffix(suffix).as_uri()
