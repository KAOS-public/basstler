"""
What a reviewer still has to read after the actions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import Recognition, counted
from semantic_diff.code_base import DefinitionPlace
from semantic_diff.definitions import Definition
from semantic_diff.source_file import LAYOUT_TOKENS, SourceFile
from semantic_diff.version_store import ChangedLine, LineMark


class NewDefinition(ValidatedJSONModel):
    """
    A function or class of the head that comes from none of the base.
    """

    place: DefinitionPlace
    """
    Where it is.
    """

    is_function: bool
    """
    Whether it is a function rather than a class.
    """

    line_count: int
    """
    Its lines holding more than white space, all to be read.
    """

    @property
    def sentence(self) -> str:
        """
        How the list names it.
        """
        kind = "function" if self.is_function else "class"
        lines = counted(self.line_count, "line")
        return f"New {kind} {self.place.label}, {lines} to read"


class LeftReason(StrEnum):
    """
    Why a line is left to read.
    """

    NEW_DEFINITION = "in a new function or class"
    """
    It is part of a function or class that did not exist.
    """

    REMOVED_DEFINITION = "in a removed function or class"
    """
    It is part of a function or class that no longer exists.
    """

    PROSE = "comment or docstring"
    """
    It holds no code.
    """

    IMPORT = "import"
    """
    It is part of an import.
    """

    OTHER_CODE = "other code"
    """
    It is code of a definition or module that exists in both versions.
    """


@dataclass(frozen=True)
class Unexplained:
    """
    The state the actions reach beside the head.
    """

    recognition: Recognition
    """
    Both, with their definitions matched.
    """

    @cached_property
    def unmatched(self) -> dict[LineMark, dict[DefinitionPlace, Definition]]:
        """
        The definitions only the state has and those only the head has.
        """
        matcher = self.recognition.matcher
        before = {pair.before for pair in matcher.pairs}
        after = {pair.after for pair in matcher.pairs}
        return {
            LineMark.REMOVED: {
                place: definition
                for place, definition in matcher.before_places.items()
                if place not in before
            },
            LineMark.ADDED: {
                place: definition
                for place, definition in matcher.after_places.items()
                if place not in after
            },
        }

    @cached_property
    def new_definitions(self) -> tuple[NewDefinition, ...]:
        """
        The functions and classes only the head has, without those inside another one.
        """
        added = self.unmatched[LineMark.ADDED]
        return tuple(
            NewDefinition(
                place,
                definition.is_function,
                sum(
                    bool(self.recognition.head.files[place.file].line(number).strip())
                    for number in definition_lines(definition)
                ),
            )
            for place, definition in added.items()
            if DefinitionPlace(place.file, definition.owner_address) not in added
        )

    @cached_property
    def lines_in_unmatched(
        self,
    ) -> dict[LineMark, frozenset[tuple[PurePosixPath, int]]]:
        """
        The file and number of every line of :attr:`unmatched`.
        """
        return {
            mark: frozenset(
                (place.file, number)
                for place, definition in definitions.items()
                for number in definition_lines(definition)
            )
            for mark, definitions in self.unmatched.items()
        }

    def reason(self, line: ChangedLine) -> LeftReason:
        """
        :param line: A line between the state and the head.
        :return: Why it is left to read.
        """
        if (line.path, line.number) in self.lines_in_unmatched[line.mark]:
            return (
                LeftReason.NEW_DEFINITION
                if line.mark is LineMark.ADDED
                else LeftReason.REMOVED_DEFINITION
            )
        kinds = self.kinds_by_line[line.mark]
        return kinds.get((line.path, line.number), LeftReason.PROSE)

    @cached_property
    def kinds_by_line(
        self,
    ) -> dict[LineMark, dict[tuple[PurePosixPath, int], LeftReason]]:
        """
        For every line of code of both, whether it is an import or other code.
        """
        return {
            mark: {
                (path, number): reason
                for path, source in code.files.items()
                for number, reason in self.code_lines(source)
            }
            for mark, code in (
                (LineMark.REMOVED, self.recognition.state),
                (LineMark.ADDED, self.recognition.head),
            )
        }

    @staticmethod
    def code_lines(source: SourceFile) -> Iterator[tuple[int, LeftReason]]:
        """
        :param source: A file.
        :return: The number of each line holding code, with what it holds; every line of
            a file that cannot be parsed.
        """
        if not source.parses:
            for number in range(1, source.line_count + 1):
                yield number, LeftReason.OTHER_CODE
            return
        prose = {
            number
            for node in ast.walk(source.tree)
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            for number in range(node.lineno, node.end_lineno + 1)
        }
        imports = {
            number
            for node in ast.walk(source.tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for number in range(node.lineno, node.end_lineno + 1)
        }
        for token in source.tokens:
            if token.type in LAYOUT_TOKENS:
                continue
            for number in range(token.start[0], token.end[0] + 1):
                if number in imports:
                    yield number, LeftReason.IMPORT
                elif number not in prose:
                    yield number, LeftReason.OTHER_CODE


def definition_lines(definition: Definition) -> range:
    """
    :param definition: A function or class.
    :return: The numbers of its lines, its decorators included.
    """
    node = definition.node
    first = min([node.lineno, *(one.lineno for one in node.decorator_list)])
    return range(first, node.end_lineno + 1)
