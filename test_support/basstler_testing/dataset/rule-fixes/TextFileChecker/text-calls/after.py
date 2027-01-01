"""
Reads and writes text through the methods of a path.
"""

from __future__ import annotations

from pathlib import Path
from basstler.text_file import TextFile

page = Path("page.html")
TextFile(path=page).write(text="→")
text = TextFile(path=page).read()
TextFile(path=page.with_suffix(".txt")).write(text=text)
