"""
Builds file URLs by putting a path another path gives after ``file://``.
"""

from __future__ import annotations

from pathlib import Path

pages = Path("pages")
root = Path("root").resolve()
suffix = ".html"
resolved = f"file://{pages.resolve()}"
absolute = "file://" + str(Path("pages").absolute())
renamed = "file://" + str(root.with_name("pages"))
page = f"file://{(root / pages).with_suffix(suffix)}"
