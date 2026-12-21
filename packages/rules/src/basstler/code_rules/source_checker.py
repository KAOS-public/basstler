"""
The base of the checkers that decide from one file's source, running none of it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import override

from basstler.class_name import HyphenatedClassName
from basstler.class_property import classproperty
from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.module_source import ModuleSource

# %% the check


class SourceChecker(CodeRuleChecker, HyphenatedClassName, ABC):
    """
    Finds the code that breaks one rule in a module's source, whatever repository the
    module belongs to.
    """

    @classproperty
    def rule_name(cls) -> str:
        """
        What the rule is chosen by on a command line, from the checker's class name.
        """
        return cls.hyphenated_class_name("Checker")

    @abstractmethod
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        """
        :param module: The module to check.
        :return: Every place in it that breaks the rule.
        """

    @override
    def violations(self, path: Path) -> Iterator[CodeRuleViolation]:
        yield from self.violations_of_module(ModuleSource(path))
