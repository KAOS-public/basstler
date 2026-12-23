"""
The document the comparison is written as: everything the page shows, in reading order.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath

from basstler.json_model import ValidatedJSONModel
from basstler.semantic_diff.code_part import CodePart

DOCUMENT_FORMAT = "basstler-semantic-diff"
"""
The name of the document's format.
"""

DOCUMENT_VERSION = 1
"""
The version of the format, raised by a change that breaks its readers.
"""

# %% lines


class RowKind(StrEnum):
    """
    What one row of a unit's lines is.
    """

    REMOVED = "removed"
    """
    A line of the base left to read.
    """

    ADDED = "added"
    """
    A line of the head left to read.
    """

    SAME = "same"
    """
    A line around those, for orientation.
    """

    FOLDED = "folded"
    """
    A run of lines proven the same.
    """


class CodeRow(ValidatedJSONModel):
    """
    One row of a unit's lines.
    """

    kind: RowKind
    """
    What it is.
    """

    text: str = ""
    """
    The line, empty for folded lines.
    """

    base_line: int | None = None
    """
    Its number in the base's file, ``None`` when the base lacks it.
    """

    head_line: int | None = None
    """
    Its number in the head's file, ``None`` when the head lacks it.
    """

    folded_lines: int = 0
    """
    How many lines are folded.
    """


# %% units


class UnitReading(ValidatedJSONModel):
    """
    One function, method, class heading, value, import or loose statement.
    """

    kind: str
    """
    What it is, in words.
    """

    name: str
    """
    Its path within the file, empty when it defines no name.
    """

    is_proven: bool
    """
    Whether it is proven the same.
    """

    verdict: str
    """
    The kind of proof, or the reason to read it, in words.
    """

    detail: str = ""
    """
    The name or condition that decided.
    """

    base_file: PurePosixPath | None = None
    """
    Its file in the base, ``None`` when it is new.
    """

    head_file: PurePosixPath | None = None
    """
    Its file in the head, ``None`` when it is removed.
    """

    base_lines_left: tuple[int, ...] = ()
    """
    The numbers of the base's lines left to read.
    """

    head_lines_left: tuple[int, ...] = ()
    """
    The numbers of the head's lines left to read.
    """

    rows: tuple[CodeRow, ...] = ()
    """
    Its lines left to read, between those around them; none when it is proven.
    """

    @property
    def lines_left(self) -> int:
        """
        How many lines are left to read.
        """
        return len(self.base_lines_left) + len(self.head_lines_left)


class CardReading(ValidatedJSONModel):
    """
    One definition at the top level of a file with what is in it, or what is loose in a
    file.
    """

    identifier: str
    """
    What tells it apart in the document.
    """

    name: str
    """
    The definition's name, empty for what is loose in a file.
    """

    file: PurePosixPath
    """
    Its file, that of the base when it is removed.
    """

    part: CodePart
    """
    Whether it ships or tests.
    """

    depth: int
    """
    How far below the first card of its chain it stands.
    """

    connection: str
    """
    Why it stands where it does, empty for the first card of a chain.
    """

    units: tuple[UnitReading, ...]
    """
    What is left to read of it, in the order of the file.
    """

    @property
    def lines_left(self) -> int:
        """
        How many lines are left to read.
        """
        return sum(unit.lines_left for unit in self.units)


class SectionReading(ValidatedJSONModel):
    """
    The cards that answer one question.
    """

    title: str
    """
    What they have in common.
    """

    explanation: str
    """
    How to read them, in a sentence.
    """

    cards: tuple[CardReading, ...]
    """
    The cards, in reading order.
    """

    @property
    def lines_left(self) -> int:
        """
        How many lines are left to read.
        """
        return sum(card.lines_left for card in self.cards)


# %% counts and other files


class PartCount(ValidatedJSONModel):
    """
    How much of one part is left to read.
    """

    part: CodePart
    """
    The part.
    """

    git_lines: int
    """
    The changed lines git shows without whitespace changes, blank ones not counted.
    """

    git_blank_lines: int
    """
    The changed blank lines it shows besides.
    """

    lines_left: int
    """
    The lines left to read here, a file that moved counting as one.
    """

    units_left: int
    """
    How many units are left to read, in whole or in part.
    """

    units_proven: int
    """
    How many changed units are proven the same.
    """

    @property
    def share_left(self) -> float | None:
        """
        The lines left for each line git shows, ``None`` when it shows none.
        """
        return self.lines_left / self.git_lines if self.git_lines else None


class MovedFile(ValidatedJSONModel):
    """
    A Python file at another path than before.
    """

    base: PurePosixPath
    """
    Its path in the base.
    """

    head: PurePosixPath
    """
    Its path in the head.
    """


class OtherFile(ValidatedJSONModel):
    """
    A changed file that is not Python, which nothing here looks into.
    """

    path: PurePosixPath
    """
    Its path, that of the base when it is removed.
    """

    added: int
    """
    The lines git counts as added.
    """

    removed: int
    """
    The lines git counts as removed.
    """


# %% the whole


class SemanticDiffDocument(ValidatedJSONModel):
    """
    A change between two commits, by function and class.
    """

    title: str
    """
    What the change is called.
    """

    url: str | None
    """
    Its pull request's page, ``None`` for two commits.
    """

    base: str
    """
    The commit it starts from.
    """

    head: str
    """
    The commit it ends at.
    """

    counts: tuple[PartCount, ...]
    """
    How much is left to read of each part.
    """

    sections: tuple[SectionReading, ...]
    """
    What is left to read, from the top.
    """

    proven: tuple[UnitReading, ...]
    """
    The changed units proven the same, by file.
    """

    moved_files: tuple[MovedFile, ...]
    """
    The Python files that moved.
    """

    other_files: tuple[OtherFile, ...]
    """
    The changed files that are not Python.
    """

    format: str = DOCUMENT_FORMAT
    """
    The format's name.
    """

    version: int = DOCUMENT_VERSION
    """
    The format's version.
    """
