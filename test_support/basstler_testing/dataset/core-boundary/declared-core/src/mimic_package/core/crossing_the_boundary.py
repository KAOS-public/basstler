"""
A core module that loads modules outside core when it is loaded, each such import marked.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import matplotlib  # violation
from matplotlib import pyplot  # violation

from mimic_package import drawing  # violation
from mimic_package.drawing import name_library  # violation

if TYPE_CHECKING:
    from matplotlib import figure
else:
    from matplotlib import figure  # violation

__all__ = ["drawing", "figure", "matplotlib", "name_library", "pyplot"]
