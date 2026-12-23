"""
The lines a change adds and removes, and what each of them holds.
"""

from __future__ import annotations

import ast
import io
import tempfile
import tokenize
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import HUNK_HEADER
from basstler.review_triage.python_source import PythonSource
from basstler.text_file import TextFile

# %% what a line holds


class LineKind(StrEnum):
    """
    What a changed line holds.
    """

    BLANK = "blank"
    """
    Nothing but whitespace.
    """

    COMMENT = "comment"
    """
    Only a comment.
    """

    DOCSTRING = "docstring"
    """
    A part of a documentation string.
    """

    CODE = "code"
    """
    Anything else.
    """


@dataclass(frozen=True)
class PythonText:
    """
    One version of a Python file, empty for a version that does not exist.
    """

    text: str
    """
    Its content.
    """

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        Its lines, without line ends.
        """
        return tuple(self.text.split("\n"))

    @cached_property
    def docstring_lines(self) -> frozenset[int]:
        """
        The numbers of the lines inside documentation strings; none for a text that is
        not valid Python.
        """
        source = PythonSource(self.text)
        if not source.parses:
            return frozenset()
        return frozenset(
            number
            for node in ast.walk(ast.parse(self.text))
            if isinstance(node, ast.stmt) and PythonSource.is_documentation(node)
            for number in range(node.lineno, node.end_lineno + 1)
        )

    @cached_property
    def string_lines(self) -> frozenset[int]:
        """
        The numbers of the lines that start inside a string spanning several lines, whose
        blank and ``#`` lines are part of a value.
        """
        if not PythonSource(self.text).parses:
            return frozenset()
        inside: set[int] = set()
        f_string_starts: list[int] = []
        for token in tokenize.generate_tokens(io.StringIO(self.text).readline):
            if token.type == tokenize.STRING:
                inside.update(range(token.start[0] + 1, token.end[0] + 1))
            elif token.type == tokenize.FSTRING_START:
                f_string_starts.append(token.start[0])
            elif token.type == tokenize.FSTRING_END:
                inside.update(range(f_string_starts.pop() + 1, token.end[0] + 1))
        return frozenset(inside)

    def kind_of(self, number: int) -> LineKind:
        """
        :param number: The number of a line, counted from one.
        :return: What the line holds.
        """
        if number in self.docstring_lines:
            return LineKind.DOCSTRING
        if number in self.string_lines:
            return LineKind.CODE
        content = self.lines[number - 1].strip()
        if not content:
            return LineKind.BLANK
        return LineKind.COMMENT if content.startswith("#") else LineKind.CODE

    def has_tree_of(self, other: PythonText) -> bool:
        """
        :param other: Another version.
        :return: Whether both are valid Python with the same syntax tree.
        """
        if not (PythonSource(self.text).parses and PythonSource(other.text).parses):
            return False
        return ast.dump(ast.parse(self.text)) == ast.dump(ast.parse(other.text))


# %% differences


@dataclass(frozen=True)
class Hunk:
    """
    One block of lines replaced between two versions.
    """

    removed: range
    """
    The numbers of its lines in the version before.
    """

    added: range
    """
    The numbers of its lines in the version after.
    """

    @classmethod
    def from_header(cls, header: str) -> Hunk:
        """
        :param header: The line opening a hunk of a diff without context lines.
        :return: The hunk.
        """
        before, after = header.split()[1:3]
        return cls(cls.numbers(before), cls.numbers(after))

    @staticmethod
    def numbers(span: str) -> range:
        """
        :param span: One side of a hunk's header, such as ``-12,3``.
        :return: The numbers of the lines it covers.
        """
        first, _, count = span[1:].partition(",")
        return range(int(first), int(first) + int(count or 1))


@dataclass(frozen=True)
class Difference:
    """
    The blocks of lines that differ between two versions of a file, as git finds them.
    """

    hunks: tuple[Hunk, ...]
    """
    The blocks, in the order of the file.
    """

    @classmethod
    def between(
        cls, git: GitCommandRunner, before: str, after: str, *options: str
    ) -> Difference:
        """
        :param git: Any repository, to run git in.
        :param before: The text of the version before.
        :param after: The text of the version after.
        :param options: Further options of ``git diff``.
        :return: What differs.
        """
        with tempfile.TemporaryDirectory() as directory:
            paths = (Path(directory) / "before", Path(directory) / "after")
            for path, text in zip(paths, (before, after), strict=True):
                content = text.strip("\n")
                TextFile(path).write(f"{content}\n" if content else "")
            result = git.attempt(
                "diff",
                "--no-index",
                "--unified=0",
                "--no-color",
                "--no-ext-diff",
                *options,
                *(path.as_posix() for path in paths),
            )
        return cls(
            tuple(
                Hunk.from_header(line)
                for line in result.output.split("\n")
                if line.startswith(HUNK_HEADER)
            )
        )

    @cached_property
    def removed(self) -> frozenset[int]:
        """
        The numbers of the lines of the version before that are gone.
        """
        return frozenset(number for hunk in self.hunks for number in hunk.removed)

    @cached_property
    def added(self) -> frozenset[int]:
        """
        The numbers of the lines of the version after that are new.
        """
        return frozenset(number for hunk in self.hunks for number in hunk.added)
