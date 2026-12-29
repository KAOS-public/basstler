"""
The modules that declare sections of ``AGENTS.md``.
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from types import ModuleType

from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.fixes import FixableChecker
from basstler.code_rules.rule import Section


@dataclass(frozen=True, kw_only=True)
class RuleModule:
    """
    A module, or a package with all of its modules, declaring sections of ``AGENTS.md``.
    """

    module: ModuleType
    """
    The module or package.
    """

    @property
    def modules(self) -> list[ModuleType]:
        """
        The module itself and, for a package, every module in it, imported.
        """
        if self.module.__spec__.submodule_search_locations is None:
            return [self.module]
        return [self.module] + [
            importlib.import_module(submodule.name)
            for submodule in pkgutil.walk_packages(
                self.module.__path__, f"{self.module.__name__}."
            )
        ]

    @property
    def sections(self) -> list[type[Section]]:
        """
        The top-level sections defined in :attr:`modules`, in alphabetical order of
        their titles.

        Sections a module only imports are not among them.
        """
        sections = [
            value
            for module in self.modules
            for value in vars(module).values()
            if isinstance(value, type)
            and issubclass(value, Section)
            and value.__module__ == module.__name__
            and value.parent is None
        ]
        return sorted(sections, key=lambda section: section.title)

    @property
    def checked_rules(self) -> tuple[Section, ...]:
        """
        Every rule in :attr:`sections` and the sections nested in them that has a
        checker.
        """
        return tuple(
            rule for section in self.sections for rule in section.checked_rules
        )

    @property
    def checkers(self) -> tuple[CodeRuleChecker, ...]:
        """
        The checker of every rule in :attr:`checked_rules`.
        """
        return tuple(rule.checker for rule in self.checked_rules)

    @property
    def fixable_rules(self) -> tuple[Section, ...]:
        """
        The rules among :attr:`checked_rules` whose checker has a fix.
        """
        return tuple(
            rule
            for rule in self.checked_rules
            if isinstance(rule.checker, FixableChecker)
        )

    @property
    def fixable_checkers(self) -> tuple[FixableChecker, ...]:
        """
        The checkers among :attr:`checkers` whose rule has a fix.
        """
        return tuple(rule.checker for rule in self.fixable_rules)
