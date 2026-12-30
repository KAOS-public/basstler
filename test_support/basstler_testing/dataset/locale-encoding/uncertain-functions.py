"""
Calls functions and methods named as those that read and write text, where nothing shows
that they take an encoding.
"""

from __future__ import annotations

import os
import shelve
import webbrowser
import zipfile
from codecs import open as open_with_codec
from pathlib import Path

mode = "rb"
page = Path("page.html")
changed = Path("page.html")
changed = open_with_codec
moved = Path("site")
moved = moved.parent


def read(box, folder: Path, page: Path | str) -> None:
    """
    Reads what may be no file.
    """
    box.read_text()  # violation
    box.write_text("→")  # violation
    box.open()  # violation
    page.read_text()  # violation


os.open("page.html", 0)  # violation
shelve.open("shelf")  # violation
zipfile.ZipFile("pages.zip").open("page.html")  # violation
changed.read_text()  # violation
moved.read_text()  # violation
open(page, mode)  # violation
open(page, "rb" if page else "r")  # violation
page.open(mode=mode)  # violation
webbrowser.open("https://example.com")
