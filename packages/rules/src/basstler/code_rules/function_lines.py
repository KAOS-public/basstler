"""
The lines of a source file a function is written on.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class FunctionLines:
    """
    The lines of one function, counting from one.
    """

    node: ast.FunctionDef | ast.AsyncFunctionDef
    """
    The function's syntax tree.
    """

    @property
    def docstring(self) -> range:
        """
        The lines of its docstring; empty where it has none.
        """
        if ast.get_docstring(self.node, clean=False) is None:
            return range(0)
        statement = self.node.body[0]
        return range(statement.lineno, statement.end_lineno + 1)

    @property
    def code(self) -> frozenset[int]:
        """
        The lines of its signature and body, without decorators and docstring.
        """
        return frozenset(range(self.node.lineno, self.node.end_lineno + 1)).difference(
            self.docstring
        )

    @property
    def body_length(self) -> int:
        """
        How many lines its body takes, blank ones and comments between its statements
        included and its docstring left out.
        """
        statements = self.node.body[1:] if self.docstring else self.node.body
        if not statements:
            return 0
        first_lines = [
            part.lineno
            for part in ast.walk(statements[0])
            if isinstance(part, ast.stmt | ast.expr)
        ]
        return self.node.end_lineno - min(first_lines) + 1
