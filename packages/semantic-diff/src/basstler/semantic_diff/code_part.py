"""
The two parts a change is counted by.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath

TEST_DIRECTORIES = frozenset({"tests", "test_support"})
"""
The names of the directories holding tests and what only tests use.
"""


class CodePart(StrEnum):
    """
    What a file's code is for.
    """

    SOURCE = "source"
    """
    What the project ships.
    """

    TESTS = "tests"
    """
    What checks it.
    """

    @classmethod
    def of_file(cls, file: PurePosixPath) -> CodePart:
        """
        :param file: A file of the project.
        :return: Its part.
        """
        in_tests = not TEST_DIRECTORIES.isdisjoint(file.parts[:-1])
        return cls.TESTS if in_tests else cls.SOURCE
