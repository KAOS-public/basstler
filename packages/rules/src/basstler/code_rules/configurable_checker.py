"""
The base of the checkers a project's settings decide on.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Self

from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.settings import CodeRulesSettings


@dataclass(frozen=True, kw_only=True)
class ConfigurableChecker(CodeRuleChecker, ABC):
    """
    Finds the code that breaks a rule each project decides a part of.
    """

    @property
    @abstractmethod
    def statement(self) -> str:
        """
        The rule the checker enforces, with what the project decided.
        """

    @abstractmethod
    def configured_by(self, *, settings: CodeRulesSettings) -> Self:
        """
        :param settings: What a project states for the check of its code.
        :return: The checker holding the project to what it states.
        """
