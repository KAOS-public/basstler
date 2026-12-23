"""
Opens compressed files, which hold bytes unless the mode asks for text.
"""

from __future__ import annotations

import bz2
import gzip
from gzip import open as open_compressed
from pathlib import Path

archive = Path("notes.gz")

gzip.open(archive, "rt", 9)  # violation
gzip.open("notes.gz", "rt", 9)  # violation
gzip.open(archive, mode="wt")  # violation
open_compressed(archive, "rt")  # violation
bz2.open(archive, "wt", newline="")  # violation
gzip.open(archive, "rt", 9, "utf-8")
gzip.open(archive, "rt", encoding="utf-8")
gzip.open("notes.gz")
gzip.open("notes.gz", "rb", 9)
