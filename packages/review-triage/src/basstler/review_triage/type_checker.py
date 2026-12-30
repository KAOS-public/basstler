"""
What a static type checker is asked about the expressions of a commit, and answers.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from krrood.patterns.interface import Interface

from basstler.review_triage.python_source import ColumnSpan, LineSpan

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
    Where an expression of a file is, as :mod:`ast` counts it.
    """

    lines: LineSpan
    """
    The lines it stands on.
    """

    columns: ColumnSpan
    """
    The columns it stands in.
    """

    @classmethod
    def from_expression(cls, *, expression: ast.expr) -> ExpressionSpan:
        """
        :param expression: An expression parsed from a file.
        :return: Where it is.
        """
        return cls(
            lines=LineSpan(lower=expression.lineno, upper=expression.end_lineno),
            columns=ColumnSpan(
                lower=expression.col_offset, upper=expression.end_col_offset
            ),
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
