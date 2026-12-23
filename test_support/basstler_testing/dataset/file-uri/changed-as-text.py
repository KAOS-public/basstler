"""
Builds file URLs from paths that were changed as text before they follow ``file://``.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

page = Path("page.html").resolve()
quoted = "file://" + quote(page.as_posix())
interpolated = f"file://{quote(page.as_posix())}"
stripped = "file:///" + page.as_posix().lstrip("/")
replaced = "file:///" + str(page).replace("\\", "/")
optional = "file://" + (str(page) if page else "")
