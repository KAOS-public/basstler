"""
Reads and writes text through paths that a name, an annotation or another path gives.
"""

from __future__ import annotations

import pathlib
from pathlib import Path

folder = pathlib.Path.cwd()
page = folder / "page.html"
page.write_text("→")
page.with_suffix(".html").read_text()
found: Path = page
found.open()


def read(folder: Path) -> str:
    """
    :return: The text of the page in the folder.
    """
    return (folder / "page.html").read_text()


read(page.parent)
