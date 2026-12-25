"""
Builds file URLs by putting a path after ``file://`` without a plain f-string field.
"""

from __future__ import annotations

from pathlib import Path

repository = Path("repository").resolve()
added = "file://" + str(repository)
page_added = "file://" + repository.as_posix() + "/page.html"
with_root = f"file:///{repository}"
