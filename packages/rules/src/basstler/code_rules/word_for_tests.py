"""
Which files of a project hold its tests.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path


class WordForTests(StrEnum):
    """
    The words in the name of a file or directory that say it is for tests.
    """

    TEST = "test"
    """
    One test.
    """

    TESTS = "tests"
    """
    Several tests.
    """

    TESTING = "testing"
    """
    Code that helps tests.
    """

    CONFTEST = "conftest"
    """
    The file pytest is configured in.
    """

    @classmethod
    def appears_in(cls, *, path: Path) -> bool:
        """
        :param path: A file's path within its repository.
        :return: Whether a directory's name holds one of the words, the file's name
            starts with one, or it ends as pytest names a test file.
        """
        stem_words = path.stem.lower().split("_")
        words = {stem_words[0]}
        if stem_words[-1] in (cls.TEST, cls.CONFTEST):
            words.add(stem_words[-1])
        for directory_name in path.parts[:-1]:
            words.update(directory_name.lower().replace("-", "_").split("_"))
        return not words.isdisjoint(cls)
