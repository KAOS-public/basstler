"""
Lists written between brackets with commas, such as parameters, arguments and elements.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import cached_property

from semantic_diff.source_file import (
    CharacterEdit,
    CharacterSpan,
    DefinitionNode,
    SourceFile,
)

ElementHolder = ast.Call | ast.List | ast.Tuple | ast.Set | ast.Dict
"""
An expression holding a list of elements.
"""

COMMA = ","
"""
What stands between two elements.
"""


def elements_of(node: ElementHolder) -> list[ast.expr | ast.keyword]:
    """
    :param node: An expression holding elements.
    :return: Its elements as written, the values standing for the entries of a dictionary.
    """
    if isinstance(node, ast.Call):
        return sorted(
            (*node.args, *node.keywords), key=lambda one: (one.lineno, one.col_offset)
        )
    return list(node.values) if isinstance(node, ast.Dict) else list(node.elts)


@dataclass(frozen=True)
class CommaList:
    """
    The pieces of such a list, found by the commas outside of the syntax tree nodes in
    it.
    """

    source: SourceFile
    """
    The file.
    """

    inside: CharacterSpan
    """
    What stands between the brackets.
    """

    nodes: tuple[CharacterSpan, ...]
    """
    Where the syntax tree has nodes in it.
    """

    @classmethod
    def of_elements(cls, source: SourceFile, node: ElementHolder) -> CommaList:
        """
        :param source: The file.
        :param node: An expression of it holding elements.
        :return: The list of its elements.
        """
        span = source.span_of(node)
        nodes = [source.span_of(one) for one in elements_of(node)]
        if isinstance(node, ast.Dict):
            nodes += [source.span_of(key) for key in node.keys if key is not None]
        if isinstance(node, ast.Call):
            start = source.span_of(node.func).end
            opening = next(
                sign for sign in source.signs_in(start, span.end) if sign.text == "("
            )
            inside = CharacterSpan(opening.span.end, span.end - 1)
        elif isinstance(node, ast.Tuple) and not cls.has_brackets(source, node):
            inside = span
        else:
            inside = CharacterSpan(span.start + 1, span.end - 1)
        return cls(source, inside, tuple(nodes))

    @staticmethod
    def has_brackets(source: SourceFile, node: ast.Tuple) -> bool:
        """
        :param source: The file.
        :param node: A tuple of it.
        :return: Whether its own brackets are written.
        """
        starts = [source.span_of(one).start for one in node.elts]
        return source.span_of(node).start < min(starts, default=len(source.text))

    @classmethod
    def of_parameters(cls, source: SourceFile, node: DefinitionNode) -> CommaList:
        """
        :param source: The file.
        :param node: A function of it.
        :return: The list of its parameters, with the signs that stand among them.
        """
        start = source.span_of(node).start
        if node.type_params:
            start = source.span_of(node.type_params[-1]).end
        end = source.span_of(node.body[0]).start
        opening, depth = None, 0
        for sign in source.signs_in(start, end):
            if sign.text in "([{":
                depth += 1
                opening = opening or sign
            elif sign.text in ")]}" and opening:
                depth -= 1
                if depth == 0:
                    inside = CharacterSpan(opening.span.end, sign.span.start)
                    break
        arguments = node.args
        nodes = [
            source.span_of(one)
            for one in ast.walk(arguments)
            if isinstance(one, ast.arg | ast.expr)
        ]
        return cls(source, inside, tuple(nodes))

    @cached_property
    def pieces(self) -> tuple[CharacterSpan, ...]:
        """
        The place of each piece, in order.
        """
        found: list[CharacterSpan] = []
        first, last = None, None
        for sign in self.source.signs_in(self.inside.start, self.inside.end):
            is_separator = sign.text == COMMA and not any(
                node.start <= sign.span.start < node.end for node in self.nodes
            )
            if not is_separator:
                first, last = first or sign, sign
            elif first:
                found.append(CharacterSpan(first.span.start, last.span.end))
                first = None
        if first:
            found.append(CharacterSpan(first.span.start, last.span.end))
        return tuple(found)

    @cached_property
    def texts(self) -> tuple[str, ...]:
        """
        Each piece as written.
        """
        return tuple(self.source.text[one.start : one.end] for one in self.pieces)

    def insertion(self, index: int, text: str) -> CharacterEdit | None:
        """
        :param index: The index the new piece gets.
        :param text: The new piece.
        :return: The edit putting it there, ``None`` when the list is too short.
        """
        if index > len(self.pieces):
            return None
        if not self.pieces:
            return CharacterEdit(self.inside, text)
        if index < len(self.pieces):
            start = self.pieces[index].start
            return CharacterEdit(CharacterSpan(start, start), f"{text}, ")
        end = self.pieces[-1].end
        return CharacterEdit(CharacterSpan(end, end), f", {text}")

    def removal(self, index: int) -> CharacterEdit | None:
        """
        :param index: The index of a piece.
        :return: The edit taking it out with one comma, ``None`` when there is none.
        """
        if index >= len(self.pieces):
            return None
        if len(self.pieces) == 1:
            return CharacterEdit(self.inside, "")
        if index + 1 < len(self.pieces):
            span = CharacterSpan(self.pieces[index].start, self.pieces[index + 1].start)
        else:
            span = CharacterSpan(self.pieces[index - 1].end, self.pieces[index].end)
        return CharacterEdit(span, "")
