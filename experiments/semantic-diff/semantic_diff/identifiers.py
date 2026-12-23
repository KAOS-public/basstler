"""
Every place a file writes a name, and what part the name plays there.
"""

from __future__ import annotations

import ast
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.code_catalogue.python_source import ParsedSource
from basstler.regular_expression import (
    CharacterClass,
    RegularExpression,
    Separator,
)

from semantic_diff.definitions import AddressedDefinitions
from semantic_diff.source_file import (
    DEFINITION_NODES,
    CharacterSpan,
    SourceFile,
)

WORD = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
"""
A word, which is a name unless it starts with a digit.
"""

DEFINING_WORD = RegularExpression.sequence(
    RegularExpression.sequence("async", Separator.WHITESPACE.one_or_more()).optional(),
    RegularExpression.either("def", "class"),
    Separator.WHITESPACE.one_or_more(),
).compiled()
"""
What stands before the name of a function or class where it is defined.
"""


class NameRole(StrEnum):
    """
    What part a name plays where it is written.
    """

    VARIABLE = "variable"
    """
    It stands alone, as a variable, parameter, function or class does.
    """

    MEMBER = "member"
    """
    It follows a dot.
    """

    KEYWORD = "keyword"
    """
    It names an argument of a call.
    """

    DEFINED = "defined"
    """
    It is the name in a ``def`` or ``class`` line.
    """

    IMPORTED = "imported"
    """
    An import statement takes it from a module.
    """

    PROSE = "prose"
    """
    A comment or documentation mentions it.
    """

    STRING = "string"
    """
    A string that is a value holds it as a word.
    """


@dataclass(frozen=True)
class NameOccurrence:
    """
    One place a name is written.
    """

    name: str
    """
    The name.
    """

    role: NameRole
    """
    What part it plays.
    """

    span: CharacterSpan
    """
    Where it is.
    """

    address: str
    """
    The address of the innermost definition holding it; a definition's own name belongs
    to what holds the definition.
    """


@dataclass(frozen=True)
class NameOccurrences:
    """
    Every place a file writes a name.
    """

    definitions: AddressedDefinitions
    """
    The file's definitions.
    """

    @property
    def source(self) -> SourceFile:
        """
        The file.
        """
        return self.definitions.source

    @cached_property
    def by_name(self) -> dict[str, tuple[NameOccurrence, ...]]:
        """
        The places of each name, in the order found.
        """
        found: dict[str, list[NameOccurrence]] = {}
        for occurrence in (*self.in_code(), *self.in_text()):
            found.setdefault(occurrence.name, []).append(occurrence)
        return {name: tuple(places) for name, places in found.items()}

    def in_code(self) -> Iterator[NameOccurrence]:
        """
        :return: The places the syntax tree names.
        """
        for node in ast.walk(self.source.tree):
            address = self.definitions.innermost_by_node[id(node)]
            for name, role, span in self.names_of(node):
                if role is NameRole.DEFINED:
                    definition = self.definitions.by_address[address]
                    yield NameOccurrence(name, role, span, definition.owner_address)
                else:
                    yield NameOccurrence(name, role, span, address)

    def names_of(self, node: ast.AST) -> Iterator[tuple[str, NameRole, CharacterSpan]]:
        """
        :param node: A node of the file.
        :return: The names the node itself writes, those of its children left out.
        """
        source = self.source
        if isinstance(node, ast.Name):
            yield node.id, NameRole.VARIABLE, source.span_of(node)
        elif isinstance(node, ast.Attribute):
            end = source.span_of(node).end
            yield (
                node.attr,
                NameRole.MEMBER,
                CharacterSpan(end - len(node.attr), end),
            )
        elif isinstance(node, ast.arg):
            start = source.span_of(node).start
            yield (
                node.arg,
                NameRole.VARIABLE,
                CharacterSpan(start, start + len(node.arg)),
            )
        elif isinstance(node, ast.keyword) and node.arg is not None:
            start = source.span_of(node).start
            yield (
                node.arg,
                NameRole.KEYWORD,
                CharacterSpan(start, start + len(node.arg)),
            )
        elif isinstance(node, DEFINITION_NODES):
            start = source.span_of(node).start
            keyword = DEFINING_WORD.match(source.text, start)
            if keyword:
                yield (
                    node.name,
                    NameRole.DEFINED,
                    CharacterSpan(keyword.end(), keyword.end() + len(node.name)),
                )
        elif isinstance(node, ast.Global | ast.Nonlocal | ast.ExceptHandler):
            yield from self.names_in_header(node)
        elif isinstance(node, ast.alias):
            span = source.span_of(node)
            if node.asname is None and "." not in node.name:
                yield node.name, NameRole.IMPORTED, span

    def names_in_header(
        self, node: ast.Global | ast.Nonlocal | ast.ExceptHandler
    ) -> Iterator[tuple[str, NameRole, CharacterSpan]]:
        """
        :param node: A node writing bare names that have no node of their own.
        :return: Those names.
        """
        start = self.source.span_of(node).start
        if isinstance(node, ast.ExceptHandler):
            if node.name is None:
                return
            start = self.source.span_of(node.type).end
            names, end = {node.name}, self.source.span_of(node.body[0]).start
        else:
            names, end = set(node.names), self.source.span_of(node).end
        for word in WORD.finditer(self.source.text, start, end):
            if word.group() in names:
                yield (
                    word.group(),
                    NameRole.VARIABLE,
                    CharacterSpan(word.start(), word.end()),
                )

    def in_text(self) -> Iterator[NameOccurrence]:
        """
        :return: The words of comments and strings.
        """
        documentation = {
            (node.value.lineno, node.value.col_offset)
            for node in ast.walk(self.source.tree)
            if isinstance(node, ast.stmt) and ParsedSource.is_documentation(node)
        }
        for token in self.source.tokens:
            if token.type not in (tokenize.COMMENT, tokenize.STRING):
                continue
            is_prose = token.type == tokenize.COMMENT or token.start in documentation
            role = NameRole.PROSE if is_prose else NameRole.STRING
            start = self.source.line_starts[token.start[0] - 1] + token.start[1]
            address = self.address_at(token.start[0])
            for word in WORD.finditer(token.string):
                if not word.group().isidentifier():
                    continue
                yield NameOccurrence(
                    word.group(),
                    role,
                    CharacterSpan(start + word.start(), start + word.end()),
                    address,
                )

    def address_at(self, line: int) -> str:
        """
        :param line: A line of the file.
        :return: The address of the innermost definition written on it.
        """
        return self.address_by_line.get(line, "")

    @cached_property
    def address_by_line(self) -> dict[int, str]:
        """
        The address of the innermost definition written on each line, with the comments
        right above it.
        """
        found: dict[int, str] = {}
        for address, definition in self.definitions.by_address.items():
            first = self.source.first_line_with_comments(definition.node)
            for number in range(first, definition.node.end_lineno + 1):
                found[number] = address
        return found
