"""
Which modules belong to a test suite, told by their paths.
"""

from __future__ import annotations

from enum import StrEnum
from fnmatch import fnmatchcase
from pathlib import Path


class PytestPathPattern(StrEnum):
    """
    The patterns of directory and file names that mark a module as part of a test suite:
    the usual test directories and the files pytest collects.
    """

    TEST_DIRECTORY = "test"
    """
    A test directory, named in the singular.
    """

    TESTS_DIRECTORY = "tests"
    """
    A test directory, named in the plural.
    """

    PREFIXED_TEST_FILE = "test_*.py"
    """
    A test file named with pytest's prefix.
    """

    SUFFIXED_TEST_FILE = "*_test.py"
    """
    A test file named with pytest's suffix.
    """

    FIXTURE_FILE = "conftest.py"
    """
    A file of pytest fixtures.
    """

    @classmethod
    def is_test_module(cls, *, path: Path) -> bool:
        """
        :param path: A Python source file.
        :return: Whether a directory or file name on its path below the working
            directory matches one of the patterns.
        """
        absolute_path = path.resolve()
        working_directory = Path.cwd()
        parts = (
            absolute_path.relative_to(working_directory).parts
            if absolute_path.is_relative_to(working_directory)
            else absolute_path.parts
        )
        return cls.matches_any_part(parts=parts)

    @classmethod
    def matches_any_part(cls, *, parts: tuple[str, ...]) -> bool:
        """
        :param parts: The directory and file names of a path.
        :return: Whether one of them matches one of the patterns.
        """
        return any(fnmatchcase(part, pattern) for part in parts for pattern in cls)
