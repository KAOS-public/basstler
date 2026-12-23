"""
The rules whose violations are counted as debt.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.class_name import ClassNameWords
from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.rule import AgentRule

# %% the rule


class RuleEnforcement(StrEnum):
    """
    What keeps a rule today, before its debt is counted.
    """

    CHECKER = "checker"
    """
    A checker of ``basstler code-rules check``.
    """

    READING = "reading"
    """
    A person reading the change: the rule is in ``AGENTS.md`` without a checker.
    """

    RUFF_RULE_OFF = "ruff rule off"
    """
    Nothing: ruff has the rule and ``pyproject.toml`` leaves it off.
    """


@dataclass(frozen=True, kw_only=True, order=True)
class DebtRule:
    """
    One rule whose violations are counted.
    """

    rule_name: str
    """
    The short name the rule is reported by.
    """

    statement: str
    """
    The rule's text.
    """

    enforcement: RuleEnforcement
    """
    What keeps the rule today.
    """

    @classmethod
    def from_checker(
        cls,
        *,
        rule: AgentRule,
        checker: CodeRuleChecker,
        enforcement: RuleEnforcement,
    ) -> DebtRule:
        """
        :param rule: The rule of ``AGENTS.md``.
        :param checker: The checker finding its violations, which names it.
        :param enforcement: What keeps the rule today.
        :return: The rule as its debt is counted.
        """
        words = ClassNameWords.split(name=type(checker).__name__)
        return cls(
            rule_name="-".join(words).lower().removesuffix("-checker"),
            statement=rule.statement,
            enforcement=enforcement,
        )


# %% where debt is counted


@dataclass(frozen=True, kw_only=True)
class CountedFiles:
    """
    Which files of a repository debt is counted in.
    """

    excluded_directory_names: frozenset[str] = frozenset({"dataset"})
    """
    The directories holding code that breaks rules on purpose.
    """

    def count_in(self, *, path: PurePosixPath) -> bool:
        """
        :param path: A file's path from the repository's root.
        :return: Whether debt is counted in it.
        """
        return self.excluded_directory_names.isdisjoint(path.parts)
