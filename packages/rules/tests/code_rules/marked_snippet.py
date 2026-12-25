"""
A source snippet whose offending lines are marked in the snippet itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.code_rules.checker import CodeRuleChecker
from basstler.text_file import TextFile

# %% the marker


class ViolationMarker(StrEnum):
    """
    The comment ending each line of a snippet that a checker must report.
    """

    COMMENT = "# violation"
    """
    Written at the end of the first line of the offending code.
    """


# %% the snippet


@dataclass(frozen=True, kw_only=True)
class MarkedSnippet:
    """
    A snippet that shows, line by line, what its checker is expected to report.
    """

    path: Path
    """
    The snippet's source file.
    """

    @cached_property
    def marked_lines(self) -> list[int]:
        """
        :return: The numbers of the lines ending in :attr:`ViolationMarker.COMMENT`,
            counting from one.
        """
        lines = TextFile(path=self.path).read().splitlines()
        return [
            number
            for number, line in enumerate(lines, start=1)
            if line.endswith(ViolationMarker.COMMENT)
        ]

    @cached_property
    def marked_code(self) -> list[str]:
        """
        :return: The lines ending in :attr:`ViolationMarker.COMMENT`, without their
            indentation.
        """
        lines = TextFile(path=self.path).read().splitlines()
        return [lines[number - 1].strip() for number in self.marked_lines]

    def reported_lines(self, *, checker: CodeRuleChecker) -> list[int]:
        """
        :return: The first line of each violation *checker* reports in the snippet.
        """
        return [
            violation.first_line for violation in checker.violations(path=self.path)
        ]

    def reported_code(self, *, checker: CodeRuleChecker) -> list[str]:
        """
        :return: The code of each violation *checker* reports in the snippet, as whole
            lines without their indentation.
        """
        lines = TextFile(path=self.path).read().splitlines()
        return [
            "\n".join(lines[violation.first_line - 1 : violation.last_line]).strip()
            for violation in checker.violations(path=self.path)
        ]
