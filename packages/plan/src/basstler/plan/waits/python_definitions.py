"""
What a Python file defines, and the lines each definition spans.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

# %% one definition


@dataclass(frozen=True, kw_only=True)
class DefinitionSpan:
    """
    A class, function, method, constant or field, and where it stands in its file.
    """

    qualified_name: str
    """
    Its name behind those of the definitions around it, dotted.
    """

    first_line: int
    """
    The line it starts on, its decorators included.
    """

    last_line: int
    """
    The line it ends on.
    """

    @property
    def name(self) -> str:
        """
        Its own name alone.
        """
        return self.qualified_name.rpartition(".")[-1]

    def holds(self, *, line_number: int) -> bool:
        """
        :param line_number: A line of the file.
        :return: Whether the definition spans it.
        """
        return self.first_line <= line_number <= self.last_line


# %% every definition of a file


@dataclass(frozen=True, kw_only=True)
class PythonDefinitions:
    """
    The definitions of one version of a Python file.
    """

    text: str
    """
    The file's content.
    """

    @cached_property
    def spans(self) -> tuple[DefinitionSpan, ...]:
        """
        Every definition, each before those inside it.

        :raises SyntaxError: If the file is not valid Python.
        """
        return tuple(
            self.spans_within(statements=ast.parse(self.text).body, enclosing=())
        )

    @classmethod
    def spans_within(
        cls, *, statements: list[ast.stmt], enclosing: tuple[str, ...]
    ) -> Iterator[DefinitionSpan]:
        """
        :param statements: The body of the file or of a class.
        :param enclosing: The names of the classes around it, outermost first.
        :return: The definitions it holds; a function's own locals are none.
        """
        for statement in statements:
            for name in cls.names_bound_by(statement=statement):
                decorators = (
                    statement.decorator_list
                    if isinstance(
                        statement,
                        ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
                    )
                    else []
                )
                yield DefinitionSpan(
                    qualified_name=".".join((*enclosing, name)),
                    first_line=min(
                        node.lineno for node in (statement, *decorators)
                    ),
                    last_line=statement.end_lineno,
                )
            if isinstance(statement, ast.ClassDef):
                yield from cls.spans_within(
                    statements=statement.body, enclosing=(*enclosing, statement.name)
                )

    @staticmethod
    def names_bound_by(*, statement: ast.stmt) -> list[str]:
        """
        :param statement: A statement of a file's or a class's body.
        :return: The names it defines; none for an import.
        """
        match statement:
            case ast.ClassDef() | ast.FunctionDef() | ast.AsyncFunctionDef():
                return [statement.name]
            case ast.AnnAssign(target=ast.Name(id=name)):
                return [name]
            case ast.Assign(targets=targets):
                return [target.id for target in targets if isinstance(target, ast.Name)]
        return []

    @cached_property
    def qualified_names(self) -> frozenset[str]:
        """
        The dotted name of every definition.
        """
        return frozenset(span.qualified_name for span in self.spans)

    def innermost_at(
        self, *, line_number: int, among: frozenset[str] | None = None
    ) -> str | None:
        """
        :param line_number: A line of the file.
        :param among: The dotted names to look for, ``None`` for every one.
        :return: The dotted name of the innermost of them spanning the line, ``None``
            when none does.
        """
        holding = [
            span.qualified_name
            for span in self.spans
            if span.holds(line_number=line_number)
            and (among is None or span.qualified_name in among)
        ]
        return holding[-1] if holding else None
