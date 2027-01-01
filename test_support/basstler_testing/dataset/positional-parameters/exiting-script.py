"""
A script that exits when it is imported, with a dataclass taking its fields positionally.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass  # violation
class PositionalFields:
    """
    A dataclass whose fields can be passed positionally.
    """

    value: int
    """
    A field.
    """


sys.exit(0)
