"""
Breaks one rule in one place, whose text the source holds only split over two f-strings.
"""

from __future__ import annotations

number = 7
# fmt: off
command = f"gh pr rev" f"iew {number}"
