"""
The code rules a project is held to, as rulesets its playbook holds.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.fixes import FixableChecker
from basstler.code_rules.rule import Section
from basstler.code_rules.exceptions import UnknownSourceRuleError
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.source_checker import SurveyedChecker
from basstler.playbook.playbook import PlaybookFile
from basstler.playbook.ruleset import Ruleset


@dataclass(frozen=True, kw_only=True)
class CodeRuleset(Ruleset[type[Section]]):
    """
    The top-level sections of ``AGENTS.md`` one rule module declares.
    """

    rule_module: RuleModule
    """
    The module, or package of modules, declaring the sections.
    """

    @property
    def rules(self) -> tuple[type[Section], ...]:
        return tuple(self.rule_module.sections)


@dataclass(frozen=True, kw_only=True)
class ProjectCodeRules:
    """
    Every code ruleset in a project's playbook.
    """

    rulesets: tuple[CodeRuleset, ...]
    """
    The rulesets, in playbook order.
    """

    @classmethod
    def from_project(cls, *, project_root: Path) -> ProjectCodeRules:
        """
        :param project_root: The project's root.
        :return: The code rulesets of the playbook the project runs basstler with.
        """
        return cls(
            rulesets=PlaybookFile(project_root=project_root)
            .read()
            .components_of(kind=CodeRuleset)
        )

    @property
    def sections(self) -> list[type[Section]]:
        """
        The top-level sections of every ruleset, each ruleset's in its own order.
        """
        return [section for ruleset in self.rulesets for section in ruleset.rules]

    @property
    def checkers(self) -> tuple[CodeRuleChecker, ...]:
        """
        The checker of every rule in every ruleset.
        """
        return tuple(
            checker
            for ruleset in self.rulesets
            for checker in ruleset.rule_module.checkers
        )

    @property
    def fixable_checkers(self) -> tuple[FixableChecker, ...]:
        """
        The checkers among :attr:`checkers` whose rule has a fix.
        """
        return tuple(
            checker
            for ruleset in self.rulesets
            for checker in ruleset.rule_module.fixable_checkers
        )

    def source_checkers(
        self, *, rule_names: list[str] | None = None
    ) -> tuple[SurveyedChecker, ...]:
        """
        :param rule_names: The :attr:`SurveyedChecker.rule_name` of each rule wanted; none
            for every rule.
        :return: Those among :attr:`checkers` that decide from source alone.
        :raises UnknownSourceRuleError: If a name is no such rule's.
        """
        by_rule_name = {
            checker.rule_name: checker
            for checker in self.checkers
            if isinstance(checker, SurveyedChecker)
        }
        wanted = rule_names or list(by_rule_name)
        unknown = tuple(name for name in wanted if name not in by_rule_name)
        if unknown:
            raise UnknownSourceRuleError(
                unknown_names=unknown, rule_names=tuple(by_rule_name)
            )
        return tuple(by_rule_name[name] for name in wanted)
