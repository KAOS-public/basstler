"""
Classes of a module that cannot be imported, so what their bases are is unknown.
"""

from __future__ import annotations

from enum import Enum

import a_module_that_is_not_installed


class WithoutBases:  # violation
    pass


class WithUnknownBase(a_module_that_is_not_installed.Base):
    pass


class Color(Enum):
    RED = 1
