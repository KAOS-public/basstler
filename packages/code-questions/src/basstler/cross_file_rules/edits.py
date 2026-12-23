"""
Changes to the text of a commit's files, and what a fixer refused to change.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from basstler.cross_file_rules.rule import HitPlace
from basstler.text_file import UTF_8, TextFile


@dataclass(frozen=True)
class SourceText:
    """
    The text of one file, addressed as a syntax tree does.
    """

    file: PurePosixPath
    """
    The file, from the commit's root.
    """

    content: bytes
    """
    Its bytes.
    """

    @classmethod
    def from_text(cls, file: PurePosixPath, text: str) -> SourceText:
        """
        :param file: The file.
        :param text: Its text.
        :return: Its content.
        """
        return cls(file, text.encode(UTF_8))

    def offset(self, line: int, column: int) -> int:
        """
        :param line: A line, counted from one.
        :param column: The bytes of the line before the place.
        :return: How many bytes the file has before it.
        """
        start = 0
        for _ in range(line - 1):
            start = self.content.index(b"\n", start) + 1
        return start + column

    def line_start(self, line: int) -> int:
        """
        :param line: A line, counted from one, or the one after the last.
        :return: How many bytes the file has before it.
        """
        if line > self.content.count(b"\n"):
            return len(self.content)
        return self.offset(line, 0)


@dataclass(frozen=True)
class SourceEdit:
    """
    A run of bytes of a file replaced by a text.
    """

    file: PurePosixPath
    """
    The file.
    """

    start: int
    """
    How many bytes the file has before the change.
    """

    end: int
    """
    How many bytes it has before what follows the change; :attr:`start` to only insert.
    """

    text: str
    """
    What is written there.
    """


@dataclass(frozen=True)
class Refusal:
    """
    A place a fixer left as it is.
    """

    place: HitPlace
    """
    The place.
    """

    reason: str
    """
    What the source does not decide, or what the change would break.
    """


@dataclass(frozen=True)
class FixPlan:
    """
    Everything a fixer changes in one commit, and what it does not.
    """

    edits: tuple[SourceEdit, ...]
    """
    The changes, none overlapping another.
    """

    refusals: tuple[Refusal, ...]
    """
    The places left as they are.
    """

    fixed: tuple[HitPlace, ...]
    """
    The places changed.
    """

    @staticmethod
    def edited(content: bytes, edits: Iterable[SourceEdit]) -> bytes:
        """
        :param content: A file's bytes.
        :param edits: The changes to it.
        :return: Its bytes with every change made, two at one place in the order given.
        """
        for edit in reversed(sorted(edits, key=lambda one: (one.start, one.end))):
            content = (
                content[: edit.start] + edit.text.encode(UTF_8) + content[edit.end :]
            )
        return content

    def write(self, checkout: Path) -> tuple[PurePosixPath, ...]:
        """
        Make every change in the files of a checkout, which must be as the commit holds
        them.

        :param checkout: The checkout.
        :return: The files changed.
        """
        by_file: dict[PurePosixPath, list[SourceEdit]] = {}
        for edit in self.edits:
            by_file.setdefault(edit.file, []).append(edit)
        for file, edits in by_file.items():
            path = TextFile(checkout / file)
            path.write(self.edited(path.read().encode(UTF_8), edits).decode(UTF_8))
        return tuple(by_file)
