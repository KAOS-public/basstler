"""
Finds the functions and modules that are longer than a line limit.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.file_change import FileChange
from basstler.code_rules.function_lines import FunctionLines
from basstler.code_rules.ruff_rules import CheckedModules
from basstler.python_source_file import PythonSourceFile
from basstler.text_file import TextFile

# %% what every limit shares


@dataclass(frozen=True, kw_only=True)
class CodeLengthChecker(CodeRuleChecker):
    """
    Finds the code that has too many lines, in the modules :attr:`modules` covers.
    """

    most_lines: int
    """
    The most lines the code may have.
    """

    modules: CheckedModules = CheckedModules.OUTSIDE_TESTS
    """
    The modules the limit holds in.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        if self.modules.includes(path=path):
            yield from self.find_overlong_code(path=path)

    @abstractmethod
    def find_overlong_code(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        """
        :param path: A Python source file the limit holds in.
        :return: The code in it with more than :attr:`most_lines` lines.
        """


# %% functions


@dataclass(frozen=True, kw_only=True)
class FunctionLengthChecker(CodeLengthChecker):
    """
    Finds the functions whose body, without its docstring, has too many lines.
    """

    most_lines: int = 20
    """
    The most lines a body may have.
    """

    intended_lines: int = 10
    """
    The most lines a body is meant to have, which the check does not hold it to.
    """

    @override
    def find_overlong_code(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        for node in ast.walk(PythonSourceFile(path=path).syntax_tree()):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            lines = FunctionLines(node=node)
            if lines.body_length <= self.most_lines:
                continue
            yield CodeRuleViolation(
                path=path,
                first_line=node.lineno,
                last_line=node.lineno,
                description=f"body of {node.name} has {lines.body_length} lines, more "
                f"than {self.most_lines}; split it, aiming for {self.intended_lines}",
                cause_lines=lines.code,
            )


# %% modules


@dataclass(frozen=True, kw_only=True)
class OverlongModule(CodeRuleViolation):
    """
    A module that is too long, which only a change making it longer answers for.
    """

    @override
    def is_caused_by(self, *, change: FileChange) -> bool:
        """
        :meth:`CodeRuleViolation.is_caused_by`, for a change making the module longer.
        """
        return change.makes_file_longer


@dataclass(frozen=True, kw_only=True)
class ModuleLengthChecker(CodeLengthChecker):
    """
    Finds the modules that have too many lines.
    """

    most_lines: int = 500
    """
    The most lines a module may have.
    """

    @override
    def find_overlong_code(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        line_count = len(TextFile(path=path).read().splitlines())
        if line_count <= self.most_lines:
            return
        yield OverlongModule(
            path=path,
            first_line=1,
            last_line=line_count,
            description=f"module has {line_count} lines, more than {self.most_lines}; "
            "move a part with a subject of its own into another module",
        )
