"""
Builds file URLs by putting a path after ``file://`` as it is made absolute.
"""

from __future__ import annotations

from pathlib import Path

pages = Path("pages")
page = "page.html"
resolved = f"file://{pages.resolve()}"
with_root = f"file:///{pages.resolve()}"
absolute = "file://" + str(Path("pages").absolute())
joined = f"file://{pages.resolve() / page}"
