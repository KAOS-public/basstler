"""
How many Python lines a reviewer reads in git's own diff of two commits.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.git.commit_range import CommitRange
from basstler.locations import FileSuffix
from basstler.semantic_diff.code_part import CodePart

# %% the lines of a diff


class DiffMark(StrEnum):
    """
    What the lines of a unified diff without context start with.
    """

    FILE = "diff --git "
    """
    The line opening a file.
    """

    BASE_FILE = "--- "
    """
    The line naming the file in the base.
    """

    HEAD_FILE = "+++ "
    """
    The line naming the file in the head.
    """

    HUNK = "@@"
    """
    The line opening the changed lines of one place.
    """

    REMOVED = "-"
    """
    A line only the base has.
    """

    ADDED = "+"
    """
    A line only the head has.
    """


NO_FILE = "/dev/null"
"""
What a diff names in place of a file one commit lacks.
"""

# %% the count


@dataclass(frozen=True)
class ChangedLines:
    """
    The lines git shows as added or removed.
    """

    with_text: int = 0
    """
    Those that are not blank.
    """

    blank: int = 0
    """
    Those that are.
    """


@dataclass(frozen=True)
class GitBaseline:
    """
    Counts the changed Python lines of git's diff without whitespace changes.
    """

    changes: CommitRange
    """
    The two commits.
    """

    def changed_lines(self) -> dict[CodePart, ChangedLines]:
        """
        :return: The changed lines of each part.
        """
        output = self.changes.git.run(
            "diff",
            "--ignore-all-space",
            "--find-renames",
            "--unified=0",
            "--no-color",
            self.changes.base_commit,
            self.changes.head_commit,
            "--",
            f"*{FileSuffix.PYTHON}",
        )
        with_text: Counter[CodePart] = Counter()
        blank: Counter[CodePart] = Counter()
        part = CodePart.SOURCE
        in_header = True
        for line in output.split("\n"):
            if line.startswith(DiffMark.FILE):
                in_header = True
            elif line.startswith(DiffMark.HUNK):
                in_header = False
            elif in_header:
                part = self.part_named(line) or part
            elif line.startswith((DiffMark.ADDED, DiffMark.REMOVED)):
                counts = with_text if line[1:].strip() else blank
                counts[part] += 1
        return {part: ChangedLines(with_text[part], blank[part]) for part in CodePart}

    @staticmethod
    def part_named(line: str) -> CodePart | None:
        """
        :param line: A line above the first hunk of a file.
        :return: The part of the file it names, ``None`` when it names none.
        """
        if not line.startswith((DiffMark.BASE_FILE, DiffMark.HEAD_FILE)):
            return None
        name = line[len(DiffMark.HEAD_FILE) :].strip()
        if name == NO_FILE:
            return None
        return CodePart.of_file(PurePosixPath(name.partition("/")[2]))
