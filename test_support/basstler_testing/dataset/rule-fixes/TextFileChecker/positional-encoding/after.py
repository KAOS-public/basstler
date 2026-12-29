"""
Reads and writes text through a path, passing the encoding by position.
"""

from __future__ import annotations

from pathlib import Path
from basstler.text_file import TextFile

page = Path("page.html")
TextFile(path=page).write(text="→")
text = TextFile(path=page).read()
