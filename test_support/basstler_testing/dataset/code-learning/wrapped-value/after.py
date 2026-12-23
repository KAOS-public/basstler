"""
Says which file is missing.
"""

from __future__ import annotations

from pathlib import Path

page = Path("page.html")
message = f"{page.as_posix()} is missing"
