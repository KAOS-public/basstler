"""
What a change did to the debt, as the command prints it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from basstler.code_rules.debt.comparison import DebtComparison
from basstler.code_rules.debt.rule import DebtRule
from basstler.code_rules.debt.scan import PlacedViolation

# %% the report


class TouchedDefinitions(StrEnum):
    """
    What a violation left in a function or class the change modified leads to.
    """

    ADVICE = "advice"
    """
    It is printed.
    """

    GATE = "gate"
    """
    It fails the change.
    """


@dataclass(frozen=True, kw_only=True)
class DebtReport:
    """
    What a change did to the debt, rule by rule.
    """

    comparison: DebtComparison
    """
    What it did.
    """

    touched: TouchedDefinitions = TouchedDefinitions.ADVICE
    """
    What a violation left in a modified definition leads to.
    """

    @property
    def passes(self) -> bool:
        """
        Whether the change may land.
        """
        if self.touched is TouchedDefinitions.GATE:
            return not (
                self.comparison.added or self.comparison.left_in_touched_definitions
            )
        return not self.comparison.added

    @property
    def groups(self) -> tuple[tuple[str, tuple[PlacedViolation, ...]], ...]:
        """
        The violations by what happened to them, each group behind its title.
        """
        return (
            ("added", self.comparison.added),
            ("removed", self.comparison.removed),
            (
                "left in what the change modified",
                self.comparison.left_in_touched_definitions,
            ),
        )

    def lines(self) -> Iterator[str]:
        """
        :return: The report, one line at a time.
        """
        rules = sorted(
            {
                violation.rule
                for _, violations in self.groups
                for violation in violations
            }
        )
        if not rules:
            yield "The change neither adds nor removes debt."
        for rule in rules:
            yield from self.lines_of_rule(rule=rule)

    def lines_of_rule(self, *, rule: DebtRule) -> Iterator[str]:
        """
        :return: The part on one rule: its name and text, then its violations by group.
        """
        yield f"{rule.rule_name} ({rule.enforcement}): {rule.statement}"
        for title, violations in self.groups:
            broken = [violation for violation in violations if violation.rule == rule]
            if not broken:
                continue
            yield f"  {len(broken)} {title}"
            yield from (f"    {violation.render()}" for violation in broken)
