"""
The examples of the hand-written fixers and the files of the experiment.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.code_learning.edits import CodeVersions
from basstler.text_file import TextFile

EXPERIMENT = Path(__file__).resolve().parents[1]
"""
The directory of the experiment.
"""

EXAMPLES = EXPERIMENT.parents[1] / "test_support/basstler_testing/dataset/rule-fixes"
"""
The directory holding one directory of examples for each hand-written fixer.
"""

CHECKER_NAMES = tuple(sorted(directory.name for directory in EXAMPLES.iterdir()))
"""
The checkers with a hand-written fixer.
"""

LEARNED = EXPERIMENT / "learned"
"""
Where the learned rules are kept.
"""


@dataclass(frozen=True, kw_only=True)
class NamedExample:
    """
    One file before and after a correction.
    """

    name: str
    """
    What the example is called.
    """

    before: str
    """
    The file's text before.
    """

    after: str
    """
    The file's text after.
    """

    @classmethod
    def first_of(cls, *, checker_name: str, count: int) -> list[NamedExample]:
        """
        :param count: How many examples to take, in alphabetical order.
        :return: The first examples of a checker's fixer.
        """
        return [
            cls(
                name=directory.name,
                before=TextFile(path=directory / "before.py").read(),
                after=TextFile(path=directory / "after.py").read(),
            )
            for directory in sorted((EXAMPLES / checker_name).iterdir())[:count]
        ]

    @staticmethod
    def count_of(*, checker_name: str) -> int:
        """
        :return: How many examples a checker's fixer has.
        """
        return len(list((EXAMPLES / checker_name).iterdir()))

    @property
    def versions(self) -> CodeVersions:
        """
        Both versions, parsed.
        """
        return CodeVersions.from_sources(before=self.before, after=self.after)
