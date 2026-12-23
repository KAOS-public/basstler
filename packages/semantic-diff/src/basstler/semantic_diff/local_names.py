"""
Which names of a function may be spelled any way: its own variables, numbered in the
order they appear.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property

from basstler.code_catalogue.python_source import ParsedSource
from basstler.semantic_diff.text_names import WholeFileReach

# %% one function


@dataclass(frozen=True)
class LocalNames:
    """
    The variables of one function.
    """

    function: ast.FunctionDef | ast.AsyncFunctionDef
    """
    The function.
    """

    @cached_property
    def body_nodes(self) -> tuple[ast.AST, ...]:
        """
        Every part of its body, from top to bottom.
        """
        return tuple(self.in_order(self.function.body))

    @staticmethod
    def in_order(nodes: list[ast.stmt]) -> Iterator[ast.AST]:
        """
        :param nodes: Statements.
        :return: Every part of them, each before what it holds.
        """
        pending: list[ast.AST] = list(reversed(nodes))
        while pending:
            node = pending.pop()
            yield node
            pending += reversed(list(ast.iter_child_nodes(node)))

    @property
    def is_plain(self) -> bool:
        """
        Whether nothing in the function looks its variables up from another function or
        by their text.
        """
        table_names = set(WholeFileReach) | {"dir"}
        return not any(
            isinstance(
                node,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.ClassDef,
                    ast.Lambda,
                    ast.Global,
                    ast.Nonlocal,
                ),
            )
            or (
                isinstance(node, (ast.Name, ast.Attribute))
                and ParsedSource.referenced_name(node) in table_names
            )
            for node in self.body_nodes
        )

    @cached_property
    def fixed_names(self) -> frozenset[str]:
        """
        The names whose spelling matters or that another part of the function binds in
        its own way: its parameters, a comprehension's variables, and whatever an
        import, an ``except`` or a ``case`` binds.
        """
        names = {
            parameter.arg
            for parameter in ast.walk(self.function.args)
            if isinstance(parameter, ast.arg)
        }
        for node in self.body_nodes:
            match node:
                case ast.comprehension():
                    names |= {
                        name.id
                        for name in ast.walk(node.target)
                        if isinstance(name, ast.Name)
                    }
                case ast.alias():
                    names.add(node.asname or node.name.partition(".")[0])
                case (
                    ast.ExceptHandler(name=str(name))
                    | ast.MatchAs(name=str(name))
                    | ast.MatchStar(name=str(name))
                    | ast.MatchMapping(rest=str(name))
                ):
                    names.add(name)
        return frozenset(names)

    @cached_property
    def numbers(self) -> Mapping[int, int]:
        """
        The number of the variable each name in the body is, by the name's identity.
        """
        if not self.is_plain:
            return {}
        names = [node for node in self.body_nodes if isinstance(node, ast.Name)]
        variables = {
            node.id for node in names if isinstance(node.ctx, ast.Store)
        } - self.fixed_names
        order: dict[str, int] = {}
        return {
            id(node): order.setdefault(node.id, len(order))
            for node in names
            if node.id in variables
        }
