"""
The page with the debt of each rule over the history of a branch.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.code_rules.debt.record import DebtRecord, RecordedViolation
from basstler.code_rules.debt.rule import RuleEnforcement
from basstler.code_rules.locations import DebtHistoryTemplate
from basstler.render_common import TemplatePage

# %% what the page shows of one rule


@dataclass(frozen=True, kw_only=True)
class DebtStep:
    """
    One commit that moved the debt of a rule.
    """

    commit_index: int
    """
    The commit's place in the history, counting from zero.
    """

    count: int
    """
    The violations the repository holds after it.
    """

    added: int
    """
    The violations it added.
    """

    removed: int
    """
    The violations it removed.
    """


@dataclass(frozen=True, kw_only=True)
class RuleCurve:
    """
    The debt of one rule over the history.
    """

    rule_name: str
    """
    The rule.
    """

    enforcement: RuleEnforcement
    """
    What keeps the rule today.
    """

    steps: tuple[DebtStep, ...]
    """
    The commits that moved it, oldest first.
    """

    @property
    def count_now(self) -> int:
        """
        The violations the newest commit holds.
        """
        return self.steps[-1].count


# %% the page


@dataclass(frozen=True, kw_only=True)
class DebtHistoryPage(TemplatePage):
    """
    One self-contained page: a curve per rule, and the pull requests that raised it or
    cut it.
    """

    records: Sequence[DebtRecord]
    """
    What each commit of the history did, oldest first.
    """

    title: str = "Rule debt over time"
    """
    The page's title.
    """

    introduction: tuple[str, ...] = ()
    """
    Paragraphs shown above the curves.
    """

    @classproperty
    def template(cls) -> str:
        return DebtHistoryTemplate.PAGE.name

    @cached_property
    def curves(self) -> tuple[RuleCurve, ...]:
        """
        A curve for every rule ever broken, the ones with the most debt first.
        """
        enforcements = {
            violation.rule_name: violation.enforcement
            for record in self.records
            for violation in (*record.added, *record.removed)
        }
        curves = [
            RuleCurve(
                rule_name=rule_name,
                enforcement=enforcement,
                steps=self.steps_of(rule_name=rule_name),
            )
            for rule_name, enforcement in enforcements.items()
        ]
        return tuple(
            sorted(curves, key=lambda curve: (-curve.count_now, curve.rule_name))
        )

    def steps_of(self, *, rule_name: str) -> tuple[DebtStep, ...]:
        """
        :return: The commits that added or removed violations of the rule.
        """
        steps = []
        count = 0
        for index, record in enumerate(self.records):
            added = self.counts_by_rule(violations=record.added)[rule_name]
            removed = self.counts_by_rule(violations=record.removed)[rule_name]
            if not added and not removed:
                continue
            count += added - removed
            steps.append(
                DebtStep(commit_index=index, count=count, added=added, removed=removed)
            )
        return tuple(steps)

    @staticmethod
    def counts_by_rule(*, violations: Sequence[RecordedViolation]) -> Counter[str]:
        """
        :return: How many violations each rule has.
        """
        return Counter(violation.rule_name for violation in violations)

    def render(self) -> str:
        """
        :return: The page's HTML.
        """
        return self.render_template(
            title=self.title,
            introduction=self.introduction,
            curves=self.curves,
            total=sum(curve.count_now for curve in self.curves),
            commits=[
                (record.pull_request_number, record.date, record.commit[:8])
                for record in self.records
            ],
        )
