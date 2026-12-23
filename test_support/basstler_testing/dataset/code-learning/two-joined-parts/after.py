"""
Joins two parts of a path as text.
"""

from __future__ import annotations

import os
from pathlib import Path

separator = os.sep
directory = "site"
page = Path(directory, "page.html")
