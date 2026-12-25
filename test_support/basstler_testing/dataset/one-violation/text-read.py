"""
Breaks one rule in one place, with no other text its check may look for.
"""

from __future__ import annotations

from pathlib import Path

Path("page.html").read_text()
