"""
What each merge did to the debt, kept as one JSON object a line.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from basstler.code_rules.debt.comparison import DebtComparison
from basstler.code_rules.debt.rule import RuleEnforcement
from basstler.code_rules.debt.scan import PlacedViolation
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% one commit


class RecordedViolation(ValidatedJSONModel):
    """
    One violation of a record.
    """

    rule_name: str
    """
    The rule broken.
    """

    enforcement: RuleEnforcement
    """
    What keeps the rule today.
    """

    path: PurePosixPath
    """
    The file.
    """

    line: int
    """
    The line.
    """

    qualified_name: str
    """
    The definition holding it.
    """

    description: str
    """
    What is wrong.
    """

    @classmethod
    def from_violation(cls, *, violation: PlacedViolation) -> RecordedViolation:
        """
        :param violation: A violation a comparison found.
        """
        return cls(
            rule_name=violation.rule.rule_name,
            enforcement=violation.rule.enforcement,
            path=violation.path,
            line=violation.line,
            qualified_name=violation.qualified_name,
            description=violation.description,
        )


class PackageCountChange(ValidatedJSONModel):
    """
    How a change moves the count of one rule in one package.
    """

    rule_name: str
    """
    The rule.
    """

    package: str
    """
    The package.
    """

    change: int
    """
    The violations gained, below zero when the count falls.
    """


class DebtRecord(ValidatedJSONModel):
    """
    What one commit of main did to the debt.
    """

    commit: str
    """
    The commit.
    """

    base: str
    """
    The commit it is compared with.
    """

    date: str
    """
    The day it was committed.
    """

    subject: str
    """
    The first line of its message.
    """

    pull_request_number: int | None
    """
    The pull request it merges, none for any other commit.
    """

    seconds: float
    """
    How long the comparison took.
    """

    added: tuple[RecordedViolation, ...]
    """
    What it added.
    """

    removed: tuple[RecordedViolation, ...]
    """
    What it removed.
    """

    left_in_touched_definitions: tuple[RecordedViolation, ...]
    """
    What it left in the definitions it modified.
    """

    count_changes: tuple[PackageCountChange, ...]
    """
    Every count per rule and package it moved.
    """

    @staticmethod
    def count_changes_of(
        *, comparison: DebtComparison
    ) -> tuple[PackageCountChange, ...]:
        """
        :return: How the counts per rule and package differ between base and head.
        """
        counts = Counter(
            (violation.rule.rule_name, violation.package)
            for violation in comparison.head_violations
        )
        counts.subtract(
            (violation.rule.rule_name, violation.package)
            for violation in comparison.base_violations
        )
        return tuple(
            PackageCountChange(rule_name=rule_name, package=package, change=change)
            for (rule_name, package), change in sorted(counts.items())
            if change
        )


# %% the file of them


@dataclass(frozen=True, kw_only=True)
class DebtRecordFile:
    """
    The records of many commits.
    """

    path: Path
    """
    The file, which need not exist yet.
    """

    def read(self) -> list[DebtRecord]:
        """
        :return: The records, in the order they were added.
        """
        if not self.path.is_file():
            return []
        return [
            DebtRecord.from_json(data=json.loads(line))
            for line in TextFile(path=self.path).read().splitlines()
        ]

    def write(self, *, records: Sequence[DebtRecord]) -> None:
        """
        Replace the file's records.
        """
        TextFile(path=self.path).write(
            text="".join(
                f"{json.dumps(record.to_json(), sort_keys=True)}\n"
                for record in records
            )
        )
