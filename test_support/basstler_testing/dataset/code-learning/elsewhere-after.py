"""
Joins paths and opens addresses in ways no example shows.
"""

from __future__ import annotations

import os
import os as system
import urllib.request
from urllib.request import urlopen
from pathlib import Path

parts = ["a", "b"]
nested = Path(Path("a", "b"), *parts)
renamed = Path("a", "b", "c", "d")
commented = os.path.join(
    "a",  # the root
    "b",
)
unrelated = system.sep.join(parts)
options = {"timeout": 5}
first = urlopen("https://example.org", timeout=30)
second = urllib.request.urlopen("https://example.org", timeout=5)
third = urllib.request.urlopen("https://example.org", **options)
fourth = urllib.request.urlopen("https://example.org", b"data")
