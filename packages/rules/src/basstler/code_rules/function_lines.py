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
    def docstrings(self) -> frozenset[int]:
        """
        The lines of its docstring and of those of the functions and classes in it.
        """
        return frozenset(
            line
            for node in ast.walk(self.node)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and ast.get_docstring(node, clean=False) is not None
            for line in range(node.body[0].lineno, node.body[0].end_lineno + 1)
        )

    @property
    def code(self) -> frozenset[int]:
        """
        The lines of its signature and body, without decorators and docstrings.
        """
        return frozenset(range(self.node.lineno, self.node.end_lineno + 1)).difference(
            self.docstrings
        )

    @property
    def body(self) -> frozenset[int]:
        """
        The lines of its body, without docstrings.
        """
        has_docstring = ast.get_docstring(self.node, clean=False) is not None
        statements = self.node.body[1:] if has_docstring else self.node.body
        if not statements:
            return frozenset()
        first_lines = [
            part.lineno
            for part in ast.walk(statements[0])
            if isinstance(part, ast.stmt | ast.expr)
        ]
        return frozenset(range(min(first_lines), self.node.end_lineno + 1)).difference(
            self.docstrings
        )
