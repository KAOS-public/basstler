"""
Code breaking four checked rules, added to a changed file by ``planted.py``.
"""

from __future__ import annotations

# %% planted

import re as planted_re  # noqa: E402
from pathlib import Path as PlantedPath  # noqa: E402


def planted_function(place: PlantedPath):  # no docstring
    print(str(PlantedPath("a/b")))  # a path turned into text
    PlantedPath("a").write_text("b")  # text written through the path
    return planted_re.compile("a+")  # a pattern written as text
