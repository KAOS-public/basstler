"""
Reads and writes text through a path built where the call is made.
"""

from __future__ import annotations

from pathlib import Path
from basstler.text_file import TextFile

directory = Path("site")
TextFile(path=directory / "page.html").write(text="→")
text = TextFile(path=directory / "page.html").read()
