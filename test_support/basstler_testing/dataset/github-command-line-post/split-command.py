"""
Posts through GitHub's command line written as a string of two parts, the first of which
is a posting command line by itself.
"""

from __future__ import annotations

command = (
    "gh issue comment 7 "  # violation
    "--body done"
)
