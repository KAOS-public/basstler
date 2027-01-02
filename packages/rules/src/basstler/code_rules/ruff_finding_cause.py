"""
Finds the code that causes a finding ruff places elsewhere in the file.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from basstler.code_rules.function_lines import FunctionLines

# %% the place of a finding


@dataclass(frozen=True, kw_only=True)
class FindingCause:
    """
    The code of a module that makes ruff report a place in it.
    """

    module: ast.Module
    """
    The module's syntax tree.
    """

    line: int
    """
    The line ruff reports, counting from one.
    """

    column: int
    """
    The column ruff reports, counting from one the bytes that :mod:`ast` counts.
    """

    end_line: int
    """
    The line the reported place ends in.
    """

    end_column: int
    """
    The column behind the reported place, counted as :attr:`column` is.
    """

    def runtime_uses_of_import(self) -> frozenset[int]:
        """
        :return: The lines using, when the module runs, the name that the import at the
            reported place binds.
        """
        names = {
            alias.asname or alias.name.partition(".")[0]
            for alias in ast.walk(self.module)
            if isinstance(alias, ast.alias)
            and (alias.lineno, alias.col_offset + 1) == (self.line, self.column)
        }
        annotations = self.postponed_annotation_nodes()
        return frozenset(
            node.lineno
            for node in ast.walk(self.module)
            if isinstance(node, ast.Name)
            and node.id in names
            and node not in annotations
        )

    def postponed_annotation_nodes(self) -> frozenset[ast.AST]:
        """
        :return: The nodes of the annotations Python does not evaluate; none where the
            module does not postpone them.
        """
        if not any(
            isinstance(statement, ast.ImportFrom)
            and statement.module == "__future__"
            and any(alias.name == "annotations" for alias in statement.names)
            for statement in self.module.body
        ):
            return frozenset()
        return frozenset(
            node for annotation in self.annotations() for node in ast.walk(annotation)
        )

    def annotations(self) -> Iterator[ast.expr]:
        """
        :return: The annotations of every parameter, return value and variable.
        """
        for node in ast.walk(self.module):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                annotation = node.returns
            elif isinstance(node, ast.arg | ast.AnnAssign):
                annotation = node.annotation
            else:
                continue
            if annotation is not None:
                yield annotation

    def end_of_branch_before_else(self) -> frozenset[int]:
        """
        :return: The lines of the statement that ends the branch in front of the ``else``
            or ``elif`` at the reported place.
        """
        return frozenset(
            line
            for node in ast.walk(self.module)
            if isinstance(node, ast.If)
            and node.orelse
            and node.body[-1].end_lineno < self.line <= node.orelse[0].lineno
            for line in range(node.body[-1].lineno, node.body[-1].end_lineno + 1)
        )

    def code_of_function(self) -> frozenset[int]:
        """
        :return: The lines of the signature and the body of the function defined at the
            reported line, docstrings left out.
        """
        return frozenset(
            line
            for node in ast.walk(self.module)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.lineno == self.line
            for line in FunctionLines(node=node).code
        )

    def code_of_call(self) -> frozenset[int]:
        """
        :return: The lines of the call whose function the reported place names; none
            where it is no such name.
        """
        reported_place = (self.line, self.column, self.end_line, self.end_column)
        return frozenset(
            line
            for node in ast.walk(self.module)
            if isinstance(node, ast.Call)
            and (
                node.func.lineno,
                node.func.col_offset + 1,
                node.func.end_lineno,
                node.func.end_col_offset + 1,
            )
            == reported_place
            for line in range(node.lineno, node.end_lineno + 1)
        )
