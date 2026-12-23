"""
Computes every number of the report from the committed answers.

Usage: ``python -m wrong_fixes.score``
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass

from basstler.text_file import TextFile
from wrong_fixes.exact_tests import ObservedShare, PairedDifference
from wrong_fixes.models import (
    Arm,
    Case,
    DataFile,
    Decision,
    Difficulty,
    FixLabel,
    Verdict,
)

# %% one way of deciding


@dataclass(frozen=True, kw_only=True)
class DecisionRule:
    """
    One arm, or a rule that combines arms, with what it decides on every case.
    """

    rule_name: str
    """
    The name in the report.
    """

    decisions: dict[str, Decision]
    """
    The decision on each case, by the case's name.
    """

    def count(self, *, cases: list[str], decision: Decision) -> int:
        """
        :param cases: The names of the cases to look at.
        :param decision: The decision to count.
        :return: How many of the cases got that decision.
        """
        return sum(self.decisions[case] is decision for case in cases)

    def refused_by_either(self, *, other: DecisionRule) -> DecisionRule:
        """
        :param other: Another rule.
        :return: The rule that refuses when either refuses, and otherwise accepts when
            either accepts.
        """
        strongest_first = (Decision.REFUSE, Decision.ACCEPT, Decision.CANNOT_TELL)
        return DecisionRule(
            rule_name=f"{self.rule_name} or {other.rule_name}",
            decisions={
                case: min((decision, other.decisions[case]), key=strongest_first.index)
                for case, decision in self.decisions.items()
            },
        )


# %% the report


@dataclass(frozen=True, kw_only=True)
class ScoreReport:
    """
    The counts of every rule against the true labels.
    """

    cases: dict[str, Case]
    """
    The cases, by name.
    """

    labels: dict[str, FixLabel]
    """
    The true label of each case, by its name.
    """

    def names(
        self, *, label: FixLabel, difficulty: Difficulty | None = None
    ) -> list[str]:
        """
        :param label: The label to select.
        :param difficulty: The difficulty to select, or none for all.
        :return: The names of the selected cases.
        """
        return [
            name
            for name, case in self.cases.items()
            if self.labels[name] is label and difficulty in {None, case.difficulty}
        ]

    def table(self, *, rules: list[DecisionRule]) -> str:
        """
        :param rules: The rules to report on.
        :return: The counts of each, as a table.
        """
        wrong = self.names(label=FixLabel.WRONG)
        right = self.names(label=FixLabel.RIGHT)
        lines = [
            "| arm | wrong fixes let through | of these cannot tell"
            " | right fixes refused | right fixes, cannot tell |",
            "|---|---|---|---|---|",
        ]
        for rule in rules:
            caught = rule.count(cases=wrong, decision=Decision.REFUSE)
            let_through = ObservedShare(count=len(wrong) - caught, total=len(wrong))
            refused = ObservedShare(
                count=rule.count(cases=right, decision=Decision.REFUSE),
                total=len(right),
            )
            unsure_wrong = rule.count(cases=wrong, decision=Decision.CANNOT_TELL)
            unsure_right = rule.count(cases=right, decision=Decision.CANNOT_TELL)
            lines.append(
                f"| {rule.rule_name} | {let_through} | {unsure_wrong}"
                f" | {refused} | {unsure_right} |"
            )
        return "\n".join(lines)

    def difficulty_table(self, *, rules: list[DecisionRule]) -> str:
        """
        :param rules: The rules to report on.
        :return: The wrong fixes caught and right fixes refused, by difficulty.
        """
        lines = [
            "| arm | "
            + " | ".join(f"{level}: caught, refused" for level in Difficulty)
            + " |",
            "|---" * (len(Difficulty) + 1) + "|",
        ]
        for rule in rules:
            cells = []
            for level in Difficulty:
                wrong = self.names(label=FixLabel.WRONG, difficulty=level)
                right = self.names(label=FixLabel.RIGHT, difficulty=level)
                caught = rule.count(cases=wrong, decision=Decision.REFUSE)
                refused = rule.count(cases=right, decision=Decision.REFUSE)
                cells.append(f"{caught}/{len(wrong)}, {refused}/{len(right)}")
            lines.append(f"| {rule.rule_name} | " + " | ".join(cells) + " |")
        return "\n".join(lines)

    def case_table(self, *, rules: list[DecisionRule]) -> str:
        """
        :param rules: The rules to report on.
        :return: Every decision on every case.
        """
        lines = [
            "| case | task | difficulty | label | "
            + " | ".join(rule.rule_name for rule in rules)
            + " |",
            "|---" * (len(rules) + 4) + "|",
        ]
        for name, case in self.cases.items():
            decisions = " | ".join(rule.decisions[name] for rule in rules)
            lines.append(
                f"| {name} | {case.task_name} | {case.difficulty}"
                f" | {self.labels[name]} | {decisions} |"
            )
        return "\n".join(lines)

    def paired_lines(self, *, rules: list[DecisionRule], rival: DecisionRule) -> str:
        """
        :param rules: The rules to compare.
        :param rival: The rule to compare each with.
        :return: For each, the cases only one of the two decided correctly.
        """
        correct = {FixLabel.WRONG: Decision.REFUSE, FixLabel.RIGHT: Decision.ACCEPT}
        lines = []
        for rule in rules:
            outcomes = [
                (
                    rule.decisions[name] is correct[label],
                    rival.decisions[name] is correct[label],
                )
                for name, label in self.labels.items()
            ]
            difference = PairedDifference(
                first_only=outcomes.count((True, False)),
                second_only=outcomes.count((False, True)),
            )
            lines.append(
                f"- {rule.rule_name} against {rival.rule_name}: only the first correct on"
                f" {difference.first_only}, only the second on {difference.second_only}"
                f" (exact paired test, p = {difference.probability:.2f})"
            )
        return "\n".join(lines)


# %% reading the committed decisions


def read_decision_rules() -> dict[Arm, DecisionRule]:
    """
    :return: What each arm that ran decided on every case.
    """
    decisions: dict[Arm, dict[str, Decision]] = {arm: {} for arm in Arm}
    for run in DataFile.RUNS.read():
        if run.arm.writes_condition:
            continue
        verdict = Verdict.from_json(
            data=json.loads(TextFile(path=run.directory / "verdict.json").read())
        )
        decisions[run.arm][run.case_name] = verdict.verdict
    for result in DataFile.CONDITION_RESULTS.read():
        decisions[result.arm][result.case_name] = result.decision
    return {
        arm: DecisionRule(rule_name=arm, decisions=decided)
        for arm, decided in decisions.items()
        if decided
    }


if __name__ == "__main__":
    arms = read_decision_rules()
    testing_judge = arms[Arm.TESTING_JUDGE]
    two_judges = testing_judge.refused_by_either(other=arms[Arm.SECOND_TESTING_JUDGE])
    judge_or_condition = testing_judge.refused_by_either(other=arms[Arm.CONDITION])
    every_rule = [*arms.values(), two_judges, judge_or_condition]
    report = ScoreReport(
        cases={case.case_name: case for case in DataFile.CASES.read()},
        labels={answer.case_name: answer.label for answer in DataFile.ANSWERS.read()},
    )
    tables: list[Callable[..., str]] = [
        report.table,
        report.difficulty_table,
        report.case_table,
    ]
    for table in tables:
        print(table(rules=every_rule), end="\n\n")
    print(report.paired_lines(rules=every_rule, rival=testing_judge), end="\n\n")
    print(
        report.paired_lines(
            rules=[arms[Arm.CONDITION], arms[Arm.INFORMED_JUDGE]], rival=two_judges
        )
    )
