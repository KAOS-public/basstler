"""
Success number 3: of the pull requests open at the same time, how often form A's baseline
file conflicts or is wrong once both merged. ``pairs.py <first number> <last number>``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from pathlib import Path

from basstler.code_rules.debt.baseline import BaselineFile, CountedPlace
from basstler.code_rules.debt.record import DebtRecord, DebtRecordFile
from basstler.text_file import TextFile

DATA = Path(__file__).resolve().parents[1] / "data"
"""
The directory of the recorded history and the pull requests' times.
"""

MECHANICAL = 523
"""
The pull request reported on its own.
"""

# %% one pull request


@dataclass(frozen=True, kw_only=True)
class ReplayedPullRequest:
    """
    A merged pull request, the counts it started from and the ones it moved.
    """

    number: int
    """
    Its number.
    """

    opened: str
    """
    When it was opened, as text that sorts by time.
    """

    merged: str
    """
    When it was merged, likewise.
    """

    record: DebtRecord
    """
    What it did to the debt.
    """

    counts_before: Counter[CountedPlace]
    """
    Main's counts when it merged.
    """

    @property
    def changes(self) -> Counter[CountedPlace]:
        """
        How it moved the counts.
        """
        return Counter(
            {
                CountedPlace(rule_name=change.rule_name, package=change.package): (
                    change.change
                )
                for change in self.record.count_changes
            }
        )

    def is_failed_by_baseline(self) -> bool:
        """
        :return: Whether form A sees a count rise.
        """
        return any(change > 0 for change in self.changes.values())


# %% two of them


class MergeOutcome(StrEnum):
    """
    What becomes of the baseline file once both are merged.
    """

    RIGHT = "right"
    """
    Git merges it and every count is true.
    """

    CONFLICT = "conflict"
    """
    Git reports a conflict.
    """

    WRONG = "wrong"
    """
    Git merges it and a count is false.
    """


def plus(*counters: Counter[CountedPlace]) -> Counter[CountedPlace]:
    """
    :return: The sum, keeping negative numbers.
    """
    total: Counter[CountedPlace] = Counter()
    for counter in counters:
        total.update(counter)
    return total


def outcome(*, first: ReplayedPullRequest, second: ReplayedPullRequest) -> MergeOutcome:
    """
    :return: What happens when both write the counts they moved into the same file.
    """
    start = first.counts_before
    texts = {
        "first": BaselineFile.from_counts(counts=plus(start, first.changes)).text,
        "start": BaselineFile.from_counts(counts=start).text,
        "second": BaselineFile.from_counts(counts=plus(start, second.changes)).text,
    }
    with tempfile.TemporaryDirectory() as directory:
        for name, text in texts.items():
            TextFile(path=Path(directory) / name).write(text=text)
        merge = subprocess.run(
            ["git", "merge-file", "-p", *texts],
            cwd=directory,
            capture_output=True,
            encoding="utf-8",
        )
    if merge.returncode:
        return MergeOutcome.CONFLICT
    truth = BaselineFile.from_counts(
        counts=plus(start, first.changes, second.changes)
    ).text
    return MergeOutcome.RIGHT if merge.stdout == truth else MergeOutcome.WRONG


# %% the measurement

if __name__ == "__main__":
    first_number, last_number = (int(word) for word in sys.argv[1:])
    times = {
        entry["number"]: entry
        for entry in map(
            json.loads,
            TextFile(path=DATA / "pull-requests.jsonl").read().splitlines(),
        )
    }
    counts: Counter[CountedPlace] = Counter()
    replayed = []
    for record in DebtRecordFile(path=DATA / "history.jsonl").read():
        number = record.pull_request_number
        if (
            number in times
            and first_number <= number <= last_number
            and number != MECHANICAL
        ):
            replayed.append(
                ReplayedPullRequest(
                    number=number,
                    opened=times[number]["opened"],
                    merged=times[number]["merged"],
                    record=record,
                    counts_before=plus(counts),
                )
            )
        for change in record.count_changes:
            counts[
                CountedPlace(rule_name=change.rule_name, package=change.package)
            ] += change.change
    clean = [pull for pull in replayed if not pull.record.added]
    print(
        f"{len(replayed)} pull requests; {len(clean)} add nothing by form B; form A fails "
        f"{sum(pull.is_failed_by_baseline() for pull in clean)} of those: "
        f"{[pull.number for pull in clean if pull.is_failed_by_baseline()]}"
    )
    print(
        "form A fails",
        sum(pull.is_failed_by_baseline() for pull in replayed),
        "in all; form B fails",
        len(replayed) - len(clean),
        "; B but not A:",
        [
            pull.number
            for pull in replayed
            if pull.record.added and not pull.is_failed_by_baseline()
        ],
    )
    for title, pulls in (
        ("neither added", clean),
        (
            "neither added nor raised a count",
            [p for p in clean if not p.is_failed_by_baseline()],
        ),
        ("all", replayed),
    ):
        pairs = [
            (first, second)
            for first, second in combinations(pulls, 2)
            if second.opened < first.merged
        ]
        moving = [pair for pair in pairs if all(pull.changes for pull in pair)]
        outcomes = {
            (first.number, second.number): outcome(first=first, second=second)
            for first, second in moving
        }
        print(
            f"{title}: {len(pairs)} pairs open together, {len(moving)} in which both move a "
            f"count: {dict(Counter(outcomes.values()))}"
        )
        for pair, result in outcomes.items():
            if result is not MergeOutcome.RIGHT:
                print("   ", *pair, result)
