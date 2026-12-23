"""
Lets the tests import the loop's modules, which belong to no distribution.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, Path(__file__).parents[1].as_posix())
