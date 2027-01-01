"""
Breaks one rule in one place, whose text the source holds only split over two strings.
"""

from __future__ import annotations

from pathlib import Path

# fmt: off
url = "file:" "//" + str(Path.cwd().resolve())
