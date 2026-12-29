"""
What a static type checker is asked about the expressions of a commit, and answers.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from krrood.patterns.interface import Interface

# %% the question


@dataclass(frozen=True, kw_only=True)
class CheckedSources:
    """
    Python files written to a directory for a type checker to read.
    """

    root: Path
    """
    The directory.
    """

    files: tuple[PurePosixPath, ...]
    """
    The files whose expressions are asked about, from the root.
    """

    import_roots: tuple[PurePosixPath, ...]
    """
    The directories modules are imported from, from the root.
    """


# %% the answer


@dataclass(frozen=True, kw_only=True)
class ExpressionSpan:
    """
    Where an expression of a file is, as :mod:`ast` counts it: lines from one, columns
    in UTF-8 bytes from zero.
    """

    start_line: int
    """
    The line it starts on.
    """

    start_column: int
    """
    The column it starts at.
    """

    end_line: int
    """
    The line it ends on.
    """

    end_column: int
    """
    The column after it.
    """

    @classmethod
    def from_expression(cls, *, expression: ast.expr) -> ExpressionSpan:
        """
        :param expression: An expression parsed from a file.
        :return: Where it is.
        """
        return cls(
            start_line=expression.lineno,
            start_column=expression.col_offset,
            end_line=expression.end_lineno,
            end_column=expression.end_col_offset,
        )


@dataclass(frozen=True, kw_only=True)
class ClassifiedExpression:
    """
    An expression a type checker finds to be an instance of one class of the checked
    sources, or of a subclass of it.
    """

    file: PurePosixPath
    """
    The file holding it, from the root of the sources.
    """

    span: ExpressionSpan
    """
    Where it is in the file.
    """

    class_name: str
    """
    The class's name.
    """


# %% the checker


class TypeChecker(Interface):
    """
    A static type checker, which never runs the code it checks.
    """

    @abstractmethod
    def classified_expressions(
        self, *, sources: CheckedSources
    ) -> tuple[ClassifiedExpression, ...]:
        """
        :param sources: The files to check.
        :return: The expressions of :attr:`CheckedSources.files` known to be instances
            of exactly one class the sources define, ``None`` aside.
        :raises TypeCheckerFailed: If the files could not be checked.
        """
