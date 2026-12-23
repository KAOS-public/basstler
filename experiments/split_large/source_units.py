"""
A file cut into units: its imports, section headers, definitions and the members of its
classes, which together hold every line once.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import StrEnum

SECTION_HEADER = "# %%"
"""
What a comment opening a section of a file starts with.
"""


class UnitName(StrEnum):
    """
    The names of the units that define nothing.
    """

    IMPORTS = "<imports>"
    """
    The import statements at the top of a module.
    """

    DOCUMENTATION = "<documentation>"
    """
    The documentation string of a module.
    """

    END = "<end>"
    """
    What follows a module's last statement.
    """


# %% one unit


@dataclass(frozen=True, kw_only=True)
class Unit:
    """
    Consecutive lines of a file that belong together.
    """

    name: str
    """
    The dotted name of the definition the lines hold, a :class:`UnitName`, a section
    header's text, or empty for a file that is not split.
    """

    lines: tuple[str, ...]
    """
    The lines, with the blank lines and comments above them, without line ends.
    """

    @property
    def is_section_header(self) -> bool:
        """
        Whether the unit is the header of a section.
        """
        return self.name.lstrip().startswith(SECTION_HEADER)


# %% cutting a module


@dataclass(frozen=True, kw_only=True)
class NamedLines:
    """
    The lines one unit's statement stands on.
    """

    name: str
    """
    The unit's name.
    """

    first: int
    """
    The first line, counted from one.
    """

    last: int
    """
    The last line.
    """


@dataclass(frozen=True, kw_only=True)
class SourceUnits:
    """
    The units of one version of a file.
    """

    text: str
    """
    The file's content.
    """

    is_python: bool
    """
    Whether it is a Python module, which is cut into definitions.
    """

    def units(self) -> tuple[Unit, ...]:
        """
        :return: The units in their order, one for the whole of any file but a module.
        """
        lines = tuple(self.text.splitlines())
        if not self.is_python:
            return (Unit(name="", lines=lines),)
        units: list[Unit] = []
        end = 0
        for named in self.statements():
            units.extend(
                self.with_section_headers(
                    unit=Unit(name=named.name, lines=lines[end : named.last]),
                    leading=named.first - end - 1,
                )
            )
            end = named.last
        if end < len(lines):
            units.append(Unit(name=UnitName.END, lines=lines[end:]))
        return tuple(self.distinctly_named(units=units))

    @staticmethod
    def distinctly_named(*, units: list[Unit]) -> Iterator[Unit]:
        """
        :param units: Units, some of which may share a name.
        :return: The units, each later one of a name numbered.
        """
        seen: Counter[str] = Counter()
        for unit in units:
            seen[unit.name] += 1
            if seen[unit.name] == 1:
                yield unit
            else:
                yield replace(unit, name=f"{unit.name}#{seen[unit.name]}")

    @staticmethod
    def with_section_headers(*, unit: Unit, leading: int) -> Iterator[Unit]:
        """
        :param unit: A unit with everything above its statement.
        :param leading: How many lines stand above its statement.
        :return: A unit for each section header above the statement, then the rest.
        """
        start = 0
        for position, line in enumerate(unit.lines[:leading]):
            if line.lstrip().startswith(SECTION_HEADER):
                yield Unit(name=line, lines=unit.lines[start : position + 1])
                start = position + 1
        yield replace(unit, lines=unit.lines[start:])

    def statements(self) -> Iterator[NamedLines]:
        """
        :return: The lines of each unit's statement, in order.
        """
        body = ast.parse(self.text).body
        if body and self.is_documentation(statement=body[0]):
            yield self.named(name=UnitName.DOCUMENTATION, statements=body[:1])
            body = body[1:]
        imports = [
            statement
            for statement in body
            if isinstance(statement, ast.Import | ast.ImportFrom)
        ]
        leading = body[: len(imports)]
        if imports and leading == imports:
            yield self.named(name=UnitName.IMPORTS, statements=imports)
            body = body[len(imports) :]
        yield from self.definitions(body=body, owner="")

    def definitions(self, *, body: list[ast.stmt], owner: str) -> Iterator[NamedLines]:
        """
        :param body: The statements of a module or class.
        :param owner: The dotted name of the class with a dot after it, empty for a
            module.
        :return: The lines of each definition, a class's header apart from its members.
        """
        position = 0
        while position < len(body):
            statement = body[position]
            following = body[position + 1 : position + 2]
            documented = (
                isinstance(statement, ast.Assign | ast.AnnAssign)
                and bool(following)
                and self.is_documentation(statement=following[0])
            )
            name = owner + self.defined_name(statement=statement)
            position += 1 + documented
            if not isinstance(statement, ast.ClassDef):
                yield self.named(
                    name=name,
                    statements=[statement, *(following if documented else [])],
                )
                continue
            documentation = (
                1 if self.is_documentation(statement=statement.body[0]) else 0
            )
            members = statement.body[documentation:]
            if not members:
                yield self.named(name=name, statements=[statement])
                continue
            first = self.first_line(statement=statement)
            last = (
                statement.body[0].end_lineno
                if documentation
                else self.first_line(statement=members[0]) - 1
            )
            yield NamedLines(name=name, first=first, last=last)
            yield from self.definitions(body=members, owner=f"{name}.")

    @classmethod
    def named(cls, *, name: str, statements: list[ast.stmt]) -> NamedLines:
        """
        :param name: A unit's name.
        :param statements: The statements it holds, in order.
        :return: The lines they stand on.
        """
        return NamedLines(
            name=name,
            first=cls.first_line(statement=statements[0]),
            last=statements[-1].end_lineno,
        )

    @staticmethod
    def first_line(*, statement: ast.stmt) -> int:
        """
        :param statement: A statement.
        :return: Its first line, that of its first decorator when it has one.
        """
        decorators = (
            statement.decorator_list
            if isinstance(
                statement, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
            )
            else []
        )
        return min(statement.lineno, *(each.lineno for each in decorators), 1 << 30)

    @staticmethod
    def is_documentation(*, statement: ast.stmt) -> bool:
        """
        :param statement: A statement.
        :return: Whether it is a string standing alone.
        """
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )

    @staticmethod
    def defined_name(*, statement: ast.stmt) -> str:
        """
        :param statement: A statement.
        :return: The name it defines, for any other statement its source.
        """
        if isinstance(statement, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            return statement.name
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
            if isinstance(statement, ast.AnnAssign)
            else []
        )
        if len(targets) == 1 and isinstance(targets[0], ast.Name):
            return targets[0].id
        return ast.unparse(statement).splitlines()[0]
