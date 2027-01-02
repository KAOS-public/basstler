"""
Which functions and classes a change moves without altering them.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Self

from basstler.code_rules.pytest_path import PytestPathPattern
from basstler.code_rules.source_project import SourceProject
from basstler.python_source_file import PythonSourceFile
from basstler.text_file import UTF_8

# %% the text of a source file


class DefinitionKeyword(StrEnum):
    """
    What the line starts with that opens a function or class.
    """

    CLASS = "class "
    """
    A class.
    """

    FUNCTION = "def "
    """
    A function.
    """

    ASYNCHRONOUS_FUNCTION = "async def "
    """
    A coroutine function.
    """


@dataclass(frozen=True, kw_only=True)
class SourceLines:
    """
    The text of a source file, line by line.
    """

    lines: tuple[str, ...]
    """
    The lines, top to bottom, without their line breaks.
    """

    @classmethod
    def from_text(cls, *, text: str) -> Self:
        """
        :param text: The text of a source file.
        :return: Its lines, counted as Python counts them.
        """
        return cls(lines=tuple(text.split("\n")))

    @classmethod
    def from_file(cls, *, path: Path) -> Self:
        """
        :param path: A source file.
        :return: Its lines, bytes that are no UTF-8 kept as surrogates, as git's output
            is read.
        """
        with path.open(encoding=UTF_8, errors="surrogateescape") as file:
            return cls.from_text(text=file.read())

    @staticmethod
    def indentation(*, line: str) -> int:
        """
        :param line: A line.
        :return: How many characters it is indented by.
        """
        return len(line) - len(line.lstrip())

    def enclosing_line(self, *, index: int) -> str | None:
        """
        :param index: The index of a line.
        :return: The nearest line above it that is indented less; none at top level.
        """
        indentation = self.indentation(line=self.lines[index])
        return next(
            (
                line
                for line in reversed(self.lines[:index])
                if line.strip() and self.indentation(line=line) < indentation
            ),
            None,
        )

    def find_passages(self, *, passage: tuple[str, ...]) -> Iterator[int]:
        """
        :param passage: Consecutive lines.
        :return: The index of each line they start at.
        """
        for index, line in enumerate(self.lines):
            if (
                line == passage[0]
                and self.lines[index : index + len(passage)] == passage
            ):
                yield index


# %% one definition


@dataclass(frozen=True, kw_only=True)
class PlacedDefinition:
    """
    A function or class, as a source file holds it.
    """

    source: SourceLines
    """
    The text of the file.
    """

    lines: range
    """
    Its lines in the file, counting from one, decorators included.
    """

    @classmethod
    def from_source_file(cls, *, path: Path) -> Iterator[Self]:
        """
        :param path: A Python source file.
        :return: Every function and class in it, nested ones too.
        """
        source = SourceLines.from_file(path=path)
        for node in ast.walk(PythonSourceFile(path=path).syntax_tree()):
            if not isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                continue
            first_line = min(
                [node.lineno, *(decorator.lineno for decorator in node.decorator_list)]
            )
            yield cls(source=source, lines=range(first_line, node.end_lineno + 1))

    @property
    def text(self) -> tuple[str, ...]:
        """
        Its source, line by line, as indented in the file.
        """
        return self.source.lines[self.lines.start - 1 : self.lines.stop - 1]

    def count_in(self, *, source: SourceLines) -> int:
        """
        :param source: The text of another version or file.
        :return: How often it certainly holds this very definition, in an enclosing
            class or function of the same header.
        """
        return sum(
            self.is_whole_at(source=source, index=index)
            for index in source.find_passages(passage=self.text)
        )

    def is_whole_at(self, *, source: SourceLines, index: int) -> bool:
        """
        :param source: A text holding the definition's lines.
        :param index: The index of the first of them.
        :return: Whether the definition there has no line before or after them and is
            enclosed as here; not where the text leaves it in doubt.
        """
        indentation = source.indentation(line=self.text[0])
        before = source.lines[index - 1] if index else ""
        if before.strip() and source.indentation(line=before) >= indentation:
            return False
        after = next(
            (line for line in source.lines[index + len(self.text) :] if line.strip()),
            "",
        )
        if source.indentation(line=after) > indentation:
            return False
        enclosing_line = source.enclosing_line(index=index)
        if enclosing_line != self.source.enclosing_line(index=self.lines.start - 1):
            return False
        return enclosing_line is None or enclosing_line.lstrip().startswith(
            tuple(DefinitionKeyword)
        )


# %% the files of a change


@dataclass(frozen=True, kw_only=True)
class CodeArea:
    """
    The code that the same rules hold for.
    """

    project: SourceProject | None
    """
    The project it belongs to.
    """

    is_test_code: bool
    """
    Whether it is part of a test suite.
    """

    @classmethod
    def from_source_file(cls, *, path: Path) -> Self:
        """
        :param path: A source file, which may be gone.
        :return: The area it is in.
        """
        return cls(
            project=SourceProject.from_source_file(path=path),
            is_test_code=PytestPathPattern.is_test_module(path=path),
        )


@dataclass(frozen=True, kw_only=True)
class MovedDefinitions:
    """
    Tells the definitions a change only moves from those it writes.
    """

    earlier_sources: dict[Path, SourceLines]
    """
    The Python source files the change touches as they were before, by their paths then.
    """

    sources: dict[Path, SourceLines]
    """
    The Python source files the change touches as they are now.
    """

    def lines_around(self, *, path: Path, lines: range) -> frozenset[int]:
        """
        :param path: A Python source file the change touches.
        :param lines: Consecutive lines in it.
        :return: The lines of every moved definition that holds all of them.
        """
        return frozenset(
            line
            for definition in PlacedDefinition.from_source_file(path=path)
            if lines.start in definition.lines
            and lines.stop - 1 in definition.lines
            and self.is_moved(definition=definition, path=path)
            for line in definition.lines
        )

    def is_moved(self, *, definition: PlacedDefinition, path: Path) -> bool:
        """
        :param definition: A definition in a file the change touches.
        :param path: The file.
        :return: Whether the same area held it before the change, at least as often as
            the changed files hold its lines now; not for a copy.
        """
        area = CodeArea.from_source_file(path=path)
        earlier_count = sum(
            definition.count_in(source=source)
            for earlier_path, source in self.earlier_sources.items()
            if CodeArea.from_source_file(path=earlier_path) == area
        )
        count = sum(
            len(list(source.find_passages(passage=definition.text)))
            for source in self.sources.values()
        )
        return count <= earlier_count
