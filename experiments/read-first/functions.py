"""The functions of a Python file, with the facts about them that a program can read."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

type FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

BRANCHES = (
    *(ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While),
    *(ast.ExceptHandler, ast.match_case),
)
"""The syntax that adds one way through a function."""


@dataclass(frozen=True, kw_only=True)
class PythonFunction:
    """A function that stands in no other function."""

    qualified_name: str
    """Its name after the names of the classes it stands in."""
    first_line: int
    """The line of its first decorator, or of its ``def``."""
    last_line: int
    """Its last line."""
    text: str
    """Its lines without indentation."""
    complexity: int
    """Its cyclomatic complexity."""
    names: frozenset[str]
    """The names its body reads and its parameters have."""

    @property
    def caller_name(self) -> str:
        """:return: The name a caller writes: the class's for a method such as ``__init__``."""
        *owners, own = self.qualified_name.split(".")
        return owners[-1] if owners and own.startswith("__") else own

    @property
    def line_count(self) -> int:
        """:return: How many lines it has."""
        return self.last_line - self.first_line + 1

    @classmethod
    def from_node(
        cls, *, node: FunctionNode, owners: tuple[str, ...], lines: list[str]
    ) -> PythonFunction:
        """
        :param owners: The classes the function stands in.
        :param lines: The lines of its file.
        """
        first_line = min(
            [node.lineno, *(decorator.lineno for decorator in node.decorator_list)]
        )
        return cls(
            qualified_name=".".join((*owners, node.name)),
            first_line=first_line,
            last_line=node.end_lineno,
            text="\n".join(map(str.strip, lines[first_line - 1 : node.end_lineno])),
            complexity=1 + sum(map(added_ways, ast.walk(node))),
            names=names_read(node),
        )


def added_ways(node: ast.AST) -> int:
    """:return: How many ways through a function one piece of syntax adds."""
    if isinstance(node, ast.BoolOp):
        return len(node.values) - 1
    if isinstance(node, ast.comprehension):
        return len(node.ifs)
    return int(isinstance(node, BRANCHES))


def names_read(node: ast.AST) -> frozenset[str]:
    """:return: The variables, attributes and parameters named below a piece of syntax."""
    return frozenset(
        name
        for inner in ast.walk(node)
        for name in (
            [inner.id]
            if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Load)
            else [inner.attr]
            if isinstance(inner, ast.Attribute)
            else [inner.arg]
            if isinstance(inner, ast.arg)
            else []
        )
    )


@dataclass(frozen=True)
class PythonText:
    """The text of a Python file."""

    text: str
    """The whole text."""

    @cached_property
    def lines(self) -> list[str]:
        """:return: The lines of the text."""
        return self.text.splitlines()

    @cached_property
    def functions(self) -> tuple[PythonFunction, ...]:
        """:return: The functions in the order they stand."""
        return tuple(self.functions_in(ast.parse(self.text), owners=()))

    @cached_property
    def class_names(self) -> dict[str, frozenset[str]]:
        """:return: The names each class reads outside its methods, by the class's name."""
        return {
            node.name: frozenset().union(
                *(
                    names_read(part)
                    for part in (*node.bases, *node.decorator_list, *node.body)
                    if not isinstance(part, FunctionNode.__value__)
                )
            )
            for node in ast.walk(ast.parse(self.text))
            if isinstance(node, ast.ClassDef)
        }

    def functions_in(
        self, scope: ast.AST, *, owners: tuple[str, ...]
    ) -> Iterator[PythonFunction]:
        """
        :param scope: A module, a class or a statement in one, such as an ``if``.
        :param owners: The classes around it.
        """
        for node in ast.iter_child_nodes(scope):
            if isinstance(node, FunctionNode.__value__):
                yield PythonFunction.from_node(
                    node=node, owners=owners, lines=self.lines
                )
                continue
            is_class = isinstance(node, ast.ClassDef)
            yield from self.functions_in(
                node, owners=(*owners, node.name) if is_class else owners
            )

    def function_at(self, line: int) -> PythonFunction | None:
        """:return: The function a line stands in."""
        return next(
            (it for it in self.functions if it.first_line <= line <= it.last_line),
            None,
        )
