"""
Reads and writes text with its encoding passed by position.
"""

from __future__ import annotations

from pathlib import Path

path = Path("notes.txt")

path.read_text("utf-8")
path.write_text("ä", "utf-8")
open(path, "w", -1, "utf-8")
path.open("w", -1, "utf-8")
