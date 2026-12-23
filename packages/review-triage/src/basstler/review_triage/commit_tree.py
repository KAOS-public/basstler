"""
The Python modules of one commit, searched for their dotted paths and definitions.
"""

from __future__ import annotations

from enum import StrEnum

from basstler.locations import FileSuffix

# %% the search


class PythonFileName(StrEnum):
    """
    The names Python gives files of a special role.
    """

    PACKAGE_INITIALIZER = f"__init__{FileSuffix.PYTHON}"
    """
    The file that makes a directory a package, its own module the package's.
    """
