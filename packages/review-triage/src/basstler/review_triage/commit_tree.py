"""
The Python modules of one commit, searched for their dotted paths and definitions.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.locations import FileSuffix
from basstler.git.commit_tree import CommitTree
from basstler.review_triage.renames import DOTTED_NAME_SEPARATOR

# %% the search


class PythonFileName(StrEnum):
    """
    The names Python gives files of a special role.
    """

    PACKAGE_INITIALIZER = f"__init__{FileSuffix.PYTHON}"
    """
    The file that makes a directory a package, its own module the package's.
    """


# %% the commit


@dataclass(frozen=True, kw_only=True)
class CommitModules:
    """
    The Python modules of one commit.
    """

    tree: CommitTree
    """
    The commit's files.
    """

    def module_path(self, *, path: PurePosixPath) -> str:
        """
        :param path: A module's file.
        :return: The dotted path the module is imported by, through every enclosing
            directory that is a package.
        """
        components = (
            [] if path.name == PythonFileName.PACKAGE_INITIALIZER else [path.stem]
        )
        package = path.parent
        while package != PurePosixPath(".") and self.tree.holds(
            path=package / PythonFileName.PACKAGE_INITIALIZER
        ):
            components.insert(0, package.name)
            package = package.parent
        return DOTTED_NAME_SEPARATOR.join(components)
