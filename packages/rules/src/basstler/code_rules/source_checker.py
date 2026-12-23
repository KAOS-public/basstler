"""
The bases of the checkers that decide from source alone, running none of it.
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
from basstler.code_rules.repository_source import RepositorySource

# %% checkers of any repository


class SurveyedChecker(CodeRuleChecker, HyphenatedClassName, ABC):
    """
    Finds the code that breaks one rule, whatever repository the code belongs to.
    """

    @classproperty
    def rule_name(cls) -> str:
        """
        What the rule is chosen by on a command line, from the checker's class name.
        """
        return cls.hyphenated_class_name(suffix="Checker")


# %% checkers of a module and those it imports


class SourceChecker(SurveyedChecker, ABC):
    """
    Finds the code that breaks one rule in a module read with the rest of its
    repository.
    """

    @abstractmethod
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param module: The module to check.
        :return: Every place in it that breaks the rule.
        """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        repository = RepositorySource.holding(path=path)
        yield from self.violations_of_module(module=repository.module_at(path=path))
