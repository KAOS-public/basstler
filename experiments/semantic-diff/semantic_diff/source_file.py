"""
One version of a Python file whose text can be edited at the places its syntax tree
names.
"""

from __future__ import annotations

import ast
import io
import tokenize
import warnings
from bisect import bisect_left
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from hashlib import blake2b
from pathlib import PurePosixPath

from basstler.code_catalogue.python_source import ParsedSource
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)

DefinitionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
"""
A syntax tree node defining a function or a class.
"""

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
"""
The nodes defining a function.
"""

DEFINITION_NODES = (*FUNCTION_NODES, ast.ClassDef)
"""
The nodes defining a function or a class.
"""

LINE_BREAK = RegularExpression.either("\r\n", "\r", "\n").compiled()
"""
What Python ends a line with; unlike :meth:`str.splitlines` it keeps form feeds in
their line.
"""

CODE_TOKEN = RegularExpression.either(
    CharacterClass.WORD_CHARACTER.one_or_more(),
    CharacterSet.any_except(CharacterClass.WORD_CHARACTER, Separator.WHITESPACE),
).compiled()
"""
A word, or a sign that is neither a word nor white space.
"""

LAYOUT_TOKENS = frozenset(
    {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
)
"""
The kinds of token that are no code: comments, and what only lays code out.
"""

BLANK = " \t\f"
"""
The characters a line may be indented with.
"""


@dataclass(frozen=True, order=True)
class CharacterSpan:
    """
    A run of characters of a text.
    """

    start: int
    """
    The index of its first character.
    """

    end: int
    """
    The index right after its last character.
    """


@dataclass(frozen=True, order=True)
class CharacterEdit:
    """
    Text replacing a run of characters.
    """

    span: CharacterSpan
    """
    What is replaced; nothing when it is empty, which inserts the text.
    """

    text: str
    """
    The text put there.
    """


@dataclass(frozen=True)
class WrittenToken:
    """
    A word or sign of a file with its place.
    """

    text: str
    """
    The word or sign; a whole string is one.
    """

    span: CharacterSpan
    """
    Where it is.
    """


@lru_cache(maxsize=400_000)
def code_of(node: ast.AST) -> str:
    """
    :param node: A syntax tree node that is not changed any more.
    :return: A digest of its code, equal for two nodes that differ only in layout and
        comments.
    """
    parts = [type(node).__name__]
    for name, value in ast.iter_fields(node):
        parts.append(name)
        if isinstance(value, ast.AST):
            parts.append(code_of(value))
        elif isinstance(value, list):
            parts.append(str(len(value)))
            parts += [
                code_of(one) if isinstance(one, ast.AST) else repr(one) for one in value
            ]
        else:
            parts.append(repr(value))
    return blake2b(
        "\0".join(parts).encode("utf-8", "surrogatepass"), digest_size=16
    ).hexdigest()


def code_tokens(text: str) -> list[str]:
    """
    :param text: Some code.
    :return: Its words and signs, without white space.
    """
    return CODE_TOKEN.findall(text)


@dataclass(frozen=True)
class SourceFile:
    """
    The text of a Python file with the places of its syntax tree in it.
    """

    path: PurePosixPath
    """
    Where the file is, from the repository's root.
    """

    text: str
    """
    Its content.
    """

    @cached_property
    def parsed(self) -> ParsedSource:
        """
        The file read by the catalogue's parser.
        """
        return ParsedSource(self.text, self.path.parent.parts)

    @property
    def parses(self) -> bool:
        """
        Whether it is valid Python whose places can be found; a leading byte order mark
        shifts them.
        """
        return (
            not self.text.startswith("\ufeff")
            and "\0" not in self.text
            and self.parsed.parses
        )

    @property
    def tree(self) -> ast.Module:
        """
        Its syntax tree.
        """
        return self.parsed.tree

    @cached_property
    def line_starts(self) -> tuple[int, ...]:
        """
        The index of each line's first character, and at last the text's length.
        """
        starts = [0, *(found.end() for found in LINE_BREAK.finditer(self.text))]
        if starts[-1] != len(self.text):
            starts.append(len(self.text))
        return tuple(starts)

    @property
    def line_count(self) -> int:
        """
        How many lines it has.
        """
        return len(self.line_starts) - 1

    def line(self, number: int) -> str:
        """
        :param number: A line, counted from one.
        :return: Its text with its line break.
        """
        return self.text[self.line_starts[number - 1] : self.line_starts[number]]

    def index_of(self, line: int, byte_column: int) -> int:
        """
        :param line: A line, counted from one.
        :param byte_column: How many bytes of it are before the place.
        :return: The index of the character at the place.
        """
        text = self.line(line)
        if text.isascii():
            return self.line_starts[line - 1] + byte_column
        before = text.encode("utf-8")[:byte_column].decode("utf-8")
        return self.line_starts[line - 1] + len(before)

    def span_of(
        self, node: ast.expr | ast.stmt | ast.arg | ast.keyword
    ) -> CharacterSpan:
        """
        :param node: A node of the file that has a place.
        :return: The characters it is written with, without decorators.
        """
        return CharacterSpan(
            self.index_of(node.lineno, node.col_offset),
            self.index_of(node.end_lineno, node.end_col_offset),
        )

    def written(self, node: ast.expr | ast.stmt | ast.arg | ast.keyword) -> str:
        """
        :param node: A node of the file that has a place.
        :return: The text it is written with.
        """
        span = self.span_of(node)
        return self.text[span.start : span.end]

    @staticmethod
    def first_line_of(statement: ast.stmt) -> int:
        """
        :param statement: A statement.
        :return: Its first line, that of its first decorator when it has any.
        """
        decorators = (
            statement.decorator_list if isinstance(statement, DEFINITION_NODES) else ()
        )
        return min([statement.lineno, *(one.lineno for one in decorators)])

    def first_line_with_comments(self, statement: ast.stmt) -> int:
        """
        :param statement: A statement that starts its line.
        :return: The first of the comment lines right above it, or its first line.
        """
        first = self.first_line_of(statement)
        while first > 1 and self.line(first - 1).strip().startswith("#"):
            first -= 1
        return first

    def edited(self, edits: Iterable[CharacterEdit]) -> SourceFile:
        """
        :param edits: Replacements that do not overlap; insertions at one place keep
            their order.
        :return: The file with all of them made.
        """
        pieces: list[str] = []
        position = 0
        for edit in sorted(edits, key=lambda one: one.span):
            pieces += (self.text[position : edit.span.start], edit.text)
            position = max(position, edit.span.end)
        return SourceFile(self.path, "".join((*pieces, self.text[position:])))

    @cached_property
    def tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        The tokens of the file, which must parse.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return tuple(tokenize.generate_tokens(io.StringIO(self.text, "").readline))

    @cached_property
    def signs(self) -> tuple[WrittenToken, ...]:
        """
        The tokens that are code, with their places.
        """
        return tuple(
            WrittenToken(
                token.string,
                CharacterSpan(
                    self.line_starts[token.start[0] - 1] + token.start[1],
                    self.line_starts[token.end[0] - 1] + token.end[1],
                ),
            )
            for token in self.tokens
            if token.type not in LAYOUT_TOKENS
        )

    def signs_in(self, start: int, end: int) -> tuple[WrittenToken, ...]:
        """
        :param start: The index of a character.
        :param end: The index of a later one.
        :return: The tokens that are code and lie between the two.
        """
        first = bisect_left(self.signs, start, key=lambda sign: sign.span.start)
        last = bisect_left(self.signs, end, key=lambda sign: sign.span.start)
        return self.signs[first:last]

    @cached_property
    def comment_lines(self) -> dict[int, str]:
        """
        The comment of each line that has one, by the line's number.
        """
        return {
            token.start[0]: token.string
            for token in self.tokens
            if token.type == tokenize.COMMENT
        }

    @cached_property
    def lines_inside_values(self) -> frozenset[int]:
        """
        The lines starting inside a string that is a value, whose indentation is part of
        the value.
        """
        documentation = {
            (node.value.lineno, node.value.col_offset)
            for node in ast.walk(self.tree)
            if isinstance(node, ast.stmt) and ParsedSource.is_documentation(node)
        }
        inside: set[int] = set()
        starts: list[int] = []
        for token in self.tokens:
            if token.type == tokenize.STRING and token.start not in documentation:
                inside.update(range(token.start[0] + 1, token.end[0] + 1))
            elif token.type == tokenize.FSTRING_START:
                starts.append(token.start[0])
            elif token.type == tokenize.FSTRING_END:
                inside.update(range(starts.pop() + 1, token.end[0] + 1))
        return frozenset(inside)

    def reindented(self, first: int, last: int, shift: int) -> str:
        """
        :param first: A line of the file.
        :param last: A later line, or the same.
        :param shift: How many spaces to add to each line, or to take when negative.
        :return: The text of those lines, moved sideways, the last one ended.
        """
        lines: list[str] = []
        for number in range(first, last + 1):
            line = self.line(number)
            if shift > 0 and line.strip() and number not in self.lines_inside_values:
                line = " " * shift + line
            elif shift < 0 and number not in self.lines_inside_values:
                indentation = len(line) - len(line.lstrip(BLANK))
                line = line[min(-shift, indentation) :]
            lines.append(line)
        text = "".join(lines)
        return text if text.endswith("\n") else f"{text}\n"

    def statement_blocks(self) -> Iterator[list[ast.stmt]]:
        """
        :return: Every list of statements in the file, outer ones first.
        """
        pending: list[ast.AST] = [self.tree]
        while pending:
            node = pending.pop(0)
            for _, value in ast.iter_fields(node):
                if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                    yield value
                    pending.extend(value)
                elif (
                    isinstance(value, list)
                    and value
                    and isinstance(value[0], ast.ExceptHandler | ast.match_case)
                ):
                    pending.extend(value)
