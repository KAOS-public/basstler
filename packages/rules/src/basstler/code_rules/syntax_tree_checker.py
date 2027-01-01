"""
The base of the checkers that read a module's concrete syntax tree.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation

# %% the check


@dataclass(frozen=True, kw_only=True)
class SyntaxTreeChecker(CodeRuleChecker, ABC):
    """
    Finds the code that breaks one rule in a module parsed to a concrete syntax tree.
    """

    @abstractmethod
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        """
        :param path: The file *module* was parsed from.
        :param module: The module to check.
        :return: Every place in it that breaks the rule.
        """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        source_file = EditablePythonSourceFile(path=path)
        if not self.may_be_broken_in(source_file=source_file):
            return
        yield from self.violations_of_module(
            path=path, module=PositionedModule.from_source(source=source_file.read())
        )
