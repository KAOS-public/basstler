"""
Finds the functions and modules that are longer than a line limit.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self, override

from basstler.code_rules.checker import CodeChange, CodeRuleViolation
from basstler.code_rules.code_lines import CodeLines
from basstler.code_rules.configurable_checker import ConfigurableChecker
from basstler.code_rules.function_lines import FunctionLines
from basstler.code_rules.ruff_rules import CheckedModules
from basstler.code_rules.settings import CodeRulesSettings
from basstler.python_source_file import PythonSourceFile

# %% what every limit shares


@dataclass(frozen=True, kw_only=True)
class CodeLengthChecker(ConfigurableChecker):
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
    Finds the functions whose body has too many lines of code.
    """

    most_lines: int = CodeRulesSettings().function_length_limit
    """
    The most lines of code a body may have.
    """

    intended_lines: int = 10
    """
    The most lines a body is meant to have, which the check does not hold it to.
    """

    @property
    @override
    def statement(self) -> str:
        return (
            f"In {self.modules}, the body of a function has at most {self.most_lines} "
            f"lines of code{self.advice}. Comments, blank lines and docstrings do not "
            "count, and a statement counts with every line it is written on"
        )

    @property
    def advice(self) -> str:
        """
        What is said after the limit on the length to aim for; nothing where the limit
        asks for no more than that.
        """
        if self.most_lines <= self.intended_lines:
            return ""
        return f"; aim for {self.intended_lines}"

    @override
    def configured_by(self, *, settings: CodeRulesSettings) -> Self:
        return replace(self, most_lines=settings.function_length_limit)

    @override
    def find_overlong_code(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        source_file = PythonSourceFile(path=path)
        code_lines = CodeLines(source_file=source_file)
        for node in ast.walk(source_file.syntax_tree()):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            lines = FunctionLines(node=node)
            if len(lines.body) <= self.most_lines:
                continue
            length = len(lines.body & code_lines.numbers)
            if length > self.most_lines:
                yield self.violation(path=path, function=lines, length=length)

    def violation(
        self, *, path: Path, function: FunctionLines, length: int
    ) -> CodeRuleViolation:
        """
        :param path: The file holding the function.
        :param function: A function that is too long.
        :param length: How many lines of code its body has.
        :return: It, as what breaks the rule.
        """
        node = function.node
        return CodeRuleViolation(
            path=path,
            first_line=node.lineno,
            last_line=node.lineno,
            description=f"body of {node.name} has {length} lines of code, more than "
            f"{self.most_lines}; split it{self.advice}",
            cause_lines=function.code,
        )


# %% modules


@dataclass(frozen=True, kw_only=True)
class OverlongModule(CodeRuleViolation):
    """
    A module that is too long, which only a change making it longer answers for.
    """

    most_lines: int
    """
    The most lines it may have.
    """

    @override
    def is_touched_by(self, *, change: CodeChange) -> bool:
        """
        :meth:`CodeRuleViolation.is_touched_by`, for a change making the module longer.
        """
        return change.find_line_growth(path=self.path) > 0

    @override
    def is_caused_by(self, *, change: CodeChange) -> bool:
        """
        :meth:`CodeRuleViolation.is_caused_by`, for a change making the module longer,
        also by code it moves there.
        """
        return self.is_touched_by(change=change)

    @override
    def is_tolerated_in(self, *, change: CodeChange) -> bool:
        """
        :meth:`CodeRuleViolation.is_tolerated_in`, for a module that was already too
        long.
        """
        return self.count_earlier_lines(change=change) > self.most_lines

    @override
    def render_tolerated(self, *, change: CodeChange) -> str:
        """
        :meth:`CodeRuleViolation.render_tolerated`, naming the length before and after.
        """
        return (
            f"Not failing the check: {self.path} was already longer than "
            f"{self.most_lines} lines and grows from "
            f"{self.count_earlier_lines(change=change)} to {self.last_line} lines"
        )

    def count_earlier_lines(self, *, change: CodeChange) -> int:
        """
        :param change: A change to the module.
        :return: How many lines the module had before it, none for a new one.
        """
        return self.last_line - change.find_line_growth(path=self.path)


@dataclass(frozen=True, kw_only=True)
class ModuleLengthChecker(CodeLengthChecker):
    """
    Finds the modules that have too many lines.
    """

    most_lines: int = CodeRulesSettings().module_length_limit
    """
    The most lines a module may have.
    """

    @property
    @override
    def statement(self) -> str:
        return (
            f"The length of {self.modules} is at most {self.most_lines} lines, "
            "comments, blank lines and docstrings included: before a change takes one "
            "past that, move a part with a subject of its own into another module. "
            "Growth of a module that was already longer is printed and does not fail "
            "the check, until the longest modules are split"
        )

    @override
    def configured_by(self, *, settings: CodeRulesSettings) -> Self:
        return replace(self, most_lines=settings.module_length_limit)

    @override
    def find_overlong_code(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        if path.is_symlink():
            return
        with path.open("rb") as file:
            line_count = sum(1 for _ in file)
        if line_count <= self.most_lines:
            return
        yield OverlongModule(
            path=path,
            most_lines=self.most_lines,
            first_line=1,
            last_line=line_count,
            description=f"module has {line_count} lines, more than {self.most_lines}; "
            "move a part with a subject of its own into another module",
        )
