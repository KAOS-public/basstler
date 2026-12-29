"""
Where the nodes of a file's syntax tree, and the names they define, stand in its text.
"""

from __future__ import annotations

import ast
import io
import re
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.class_property import classproperty
from basstler.regular_expression import RegularExpression, Separator

# %% definition keywords


class DefinitionKeyword(StrEnum):
    """
    The keywords that start the definition of a function or a class.
    """

    FUNCTION = "def"
    """
    Starts a function's definition.
    """

    CLASS = "class"
    """
    Starts a class's definition.
    """


# %% positions in a file's text


@dataclass(frozen=True, kw_only=True)
class TextEdit:
    """
    A run of a file's text replaced by another.
    """

    start: int
    """
    The offset of the first character replaced.
    """

    end: int
    """
    The offset after the last character replaced.
    """

    replacement: str
    """
    What replaces the run.
    """


@dataclass(frozen=True, kw_only=True)
class SourcePositions:
    """
    Converts the line and column positions of a file's syntax tree and tokens into
    offsets in its text.
    """

    text: str
    """
    The file's content.
    """

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        The file's lines with their line ends, split where Python splits them.
        """
        return tuple(io.StringIO(self.text, newline="").readlines())

    @cached_property
    def line_starts(self) -> tuple[int, ...]:
        """
        The offset of each line's first character.
        """
        starts = [0]
        for line in self.lines:
            starts.append(starts[-1] + len(line))
        return tuple(starts)

    def text_of_lines(self, *, first: int, end: int) -> str:
        """
        :param first: A line, counted from one.
        :param end: The line after the last one wanted.
        :return: Those lines' text, with their line ends.
        """
        return self.text[self.line_starts[first - 1] : self.line_starts[end - 1]]

    def edited(self, *, edits: Collection[TextEdit]) -> str:
        """
        :param edits: Runs of the text to replace, none overlapping another.
        :return: The text with every run replaced, one inserted where another starts
            standing before it.
        """
        text = self.text
        for edit in sorted(
            edits, key=lambda edit: (edit.start, edit.end), reverse=True
        ):
            text = text[: edit.start] + edit.replacement + text[edit.end :]
        return text

    def node_offset(self, *, line: int, byte_column: int) -> int:
        """
        :param line: A line, counted from one, as a syntax tree gives it.
        :param byte_column: A column in UTF-8 bytes, as a syntax tree gives it.
        :return: The offset of that position.
        """
        prefix = self.lines[line - 1].encode()[:byte_column].decode()
        return self.line_starts[line - 1] + len(prefix)

    def token_offset(self, *, position: tuple[int, int]) -> int:
        """
        :param position: A line and character column, as :mod:`tokenize` gives them.
        :return: The offset of that position.
        """
        line, column = position
        return self.line_starts[line - 1] + column

    @classproperty
    def definition_keywords(cls) -> re.Pattern[str]:
        """
        Matches the keywords of a function or class definition up to its name.
        """
        return RegularExpression.sequence(
            RegularExpression.sequence(
                "async", Separator.WHITESPACE.one_or_more()
            ).optional(),
            RegularExpression.either(*DefinitionKeyword),
            Separator.WHITESPACE.one_or_more(),
        ).compiled()

    def definition_name_offset(
        self, *, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> int:
        """
        :param node: A function or class definition.
        :return: The offset of the name it defines, or of its keyword when no name
            follows it on its line.
        """
        start = self.node_offset(line=node.lineno, byte_column=node.col_offset)
        line_start = self.line_starts[node.lineno - 1]
        keywords = self.definition_keywords.match(
            self.lines[node.lineno - 1], start - line_start
        )
        return start if keywords is None else line_start + keywords.end()
