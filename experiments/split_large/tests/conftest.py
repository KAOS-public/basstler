"""
Puts the splitting modules on the import path of their tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, Path(__file__).parent.parent.as_posix())
