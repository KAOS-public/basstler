"""
Which functions and classes a change moves without altering them.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Self

from basstler.code_rules.prose_length import ToolDirective
from basstler.code_rules.pytest_path import PytestPathPattern
from basstler.code_rules.ruleset import ProjectFiles
from basstler.code_rules.source_project import SourceProject
from basstler.python_source_file import PythonSourceText
from basstler.text_file import UTF_8

# %% one definition


@dataclass(frozen=True, kw_only=True)
class DefinitionCode:
    """
    The code of a function or class, which is the same wherever it stands.
    """

    lines: tuple[str, ...]
    """
    Its source, line by line, decorators included.
    """

    enclosing_headers: tuple[tuple[str, ...], ...]
    """
    The lines in front of the body of each function and class around it, outermost
    first.
    """


@dataclass(frozen=True, kw_only=True)
class PlacedDefinition:
    """
    A function or class, as a source file holds it.
    """

    code: DefinitionCode
    """
    Its code.
    """

    line_numbers: range
    """
    The numbers of its lines in the file, counting from one.
    """

    def holds(self, *, line_numbers: range) -> bool:
        """
        :param line_numbers: The numbers of consecutive lines in the file.
        :return: Whether all of them are among its own.
        """
        return (
            line_numbers.start in self.line_numbers
            and line_numbers.stop - 1 in self.line_numbers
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

    is_excluded: bool
    """
    Whether the project leaves it unchecked.
    """

    is_test_code: bool
    """
    Whether it is part of a test suite.
    """

    suppressions: frozenset[str]
    """
    The comments on a line of their own that may keep lint rules off the whole file.
    """


@dataclass(frozen=True, kw_only=True)
class SourceVersion(PythonSourceText):
    """
    A source file as it is before or after a change.
    """

    path: Path
    """
    Where the file is in this version, which may be gone by now.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> Self:
        """
        :param path: A source file.
        :return: The version of it that is there now.
        """
        with path.open(encoding=UTF_8, errors="surrogateescape") as file:
            return cls(path=path, text=file.read())

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        The lines, top to bottom, counted as Python counts them.
        """
        return tuple(self.text.split("\n"))

    @cached_property
    def indices_by_line(self) -> Mapping[str, Sequence[int]]:
        """
        Where in :attr:`lines` each line stands.
        """
        indices = defaultdict(list)
        for index, line in enumerate(self.lines):
            indices[line].append(index)
        return dict(indices)

    @cached_property
    def area(self) -> CodeArea:
        """
        The area the file is in.
        """
        return CodeArea(
            project=SourceProject.from_source_file(path=self.path),
            is_excluded=not ProjectFiles.group_by_project(paths=(self.path,)),
            is_test_code=PytestPathPattern.is_test_module(path=self.path),
            suppressions=frozenset(
                line.strip()
                for line in self.lines
                if line.lstrip().startswith("#")
                and any(
                    directive in line.lower()
                    for directive in (
                        ToolDirective.LINT_SUPPRESSION,
                        ToolDirective.RUFF,
                    )
                )
            ),
        )

    @cached_property
    def definitions(self) -> tuple[PlacedDefinition, ...]:
        """
        Every function and class that only functions and classes enclose; none where the
        source is not valid Python.
        """
        if not self.parses:
            return ()
        return tuple(
            self.find_definitions(
                statements=self.syntax_tree.body, enclosing_headers=()
            )
        )

    @cached_property
    def definition_counts(self) -> Counter[DefinitionCode]:
        """
        How often :attr:`definitions` holds the same code.
        """
        return Counter(definition.code for definition in self.definitions)

    def find_definitions(
        self,
        *,
        statements: Sequence[ast.stmt],
        enclosing_headers: tuple[tuple[str, ...], ...],
    ) -> Iterator[PlacedDefinition]:
        """
        :param statements: The body of the module or of a function or class in it.
        :param enclosing_headers: The headers of that function or class and of those
            around it.
        :return: The functions and classes among the statements and within those.
        """
        for statement in statements:
            if not isinstance(
                statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                continue
            first_line = self.first_line_of(statement=statement)
            line_numbers = range(first_line, statement.end_lineno + 1)
            yield PlacedDefinition(
                code=DefinitionCode(
                    lines=self.lines_at(line_numbers=line_numbers),
                    enclosing_headers=enclosing_headers,
                ),
                line_numbers=line_numbers,
            )
            header = range(first_line, self.first_line_of(statement=statement.body[0]))
            yield from self.find_definitions(
                statements=statement.body,
                enclosing_headers=(
                    *enclosing_headers,
                    self.lines_at(line_numbers=header),
                ),
            )

    @staticmethod
    def first_line_of(*, statement: ast.stmt) -> int:
        """
        :param statement: A statement.
        :return: The number of its first line, which may be a decorator's.
        """
        if not isinstance(
            statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
        ):
            return statement.lineno
        return min(part.lineno for part in (statement, *statement.decorator_list))

    def lines_at(self, *, line_numbers: range) -> tuple[str, ...]:
        """
        :param line_numbers: The numbers of consecutive lines, counting from one.
        :return: The lines.
        """
        return self.lines[line_numbers.start - 1 : line_numbers.stop - 1]

    def may_hold(self, *, code: DefinitionCode) -> bool:
        """
        :param code: The code of a definition.
        :return: Whether each of its lines stands somewhere in the source.
        """
        return all(line in self.indices_by_line for line in code.lines)

    def count_passages(self, *, code: DefinitionCode) -> int:
        """
        :param code: The code of a definition.
        :return: How often its lines stand in the source, be it as code or not.
        """
        return sum(
            self.lines[index : index + len(code.lines)] == code.lines
            for index in self.indices_by_line.get(code.lines[0], ())
        )


@dataclass(frozen=True, kw_only=True)
class ComparedSource:
    """
    A source file a change touches, compared with all that the change touches.
    """

    source: SourceVersion
    """
    The file as it is now.
    """

    earlier_versions: tuple[SourceVersion, ...]
    """
    Every Python source file the change touches, as it was before.
    """

    versions: tuple[SourceVersion, ...]
    """
    Every Python source file the change touches, as it is now.
    """

    @cached_property
    def moved_definitions(self) -> tuple[PlacedDefinition, ...]:
        """
        The functions and classes of :attr:`source` that the change only moves.
        """
        return tuple(
            definition
            for definition in self.source.definitions
            if self.is_moved(code=definition.code)
        )

    def is_moved(self, *, code: DefinitionCode) -> bool:
        """
        :param code: The code of a definition of :attr:`source`.
        :return: Whether the same area held it before the change, at least as often as
            the changed files hold its lines now; not for a copy.
        """
        earlier_count = sum(
            earlier.definition_counts[code]
            for earlier in self.earlier_versions
            if earlier.may_hold(code=code) and earlier.area == self.source.area
        )
        if not earlier_count:
            return False
        count = sum(version.count_passages(code=code) for version in self.versions)
        return count <= earlier_count

    def find_moved_lines_around(self, *, line_numbers: range) -> frozenset[int]:
        """
        :param line_numbers: The numbers of consecutive lines of :attr:`source`.
        :return: The numbers of the lines of every moved definition holding all of them.
        """
        return frozenset(
            line_number
            for definition in self.moved_definitions
            if definition.holds(line_numbers=line_numbers)
            for line_number in definition.line_numbers
        )
