"""
Stands in for :mod:`basstler.personal_notes.session_notes` failing once it has printed
the row of the pointer.
"""

from __future__ import annotations

import sys

from basstler.personal_notes.pointer import PointerState

print(f"pointer\t{PointerState.NONE}")
sys.exit(1)
