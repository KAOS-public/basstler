"""
Opens files compressed with :mod:`lzma`, for text and for bytes.
"""

from __future__ import annotations

import lzma

lzma.open("notes.xz", "rt")  # violation
lzma.open("notes.xz", "rt", encoding="utf-8")
lzma.open("notes.xz")
