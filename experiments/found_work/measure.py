"""
Recomputes every number of the report from the raw data beside it.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from statistics import mean
from typing import Any

from basstler.affected_tests import PytestExitStatus
from basstler.text_file import TextFile
from accept import FindingState
from draw_list import DATA, Origin

KNOWN_BUGS = 11
"""
How many records hold the bugs known before the first round.
"""


@dataclass(frozen=True)
class Share:
    """
    How many of a sample have a property.
    """

    count: int
    """
    How many have it.
    """

    total: int
    """
    The size of the sample.
    """

    @property
    def interval(self) -> tuple[float, float]:
        """
        The Wilson interval that holds the true share in 95 of 100 such samples.
        """
        deviations = 1.96
        fraction = self.count / self.total
        spread = deviations**2 / self.total
        centre = (fraction + spread / 2) / (1 + spread)
        variance = fraction * (1 - fraction) / self.total
        margin = (
            deviations * math.sqrt(variance + spread / (4 * self.total)) / (1 + spread)
        )
        return max(0.0, centre - margin), min(1.0, centre + margin)

    def __str__(self) -> str:
        """
        :return: The count, the share and its interval.
        """
        if self.total == 0:
            return "0 of 0"
        low, high = self.interval
        return (
            f"{self.count} of {self.total} = {self.count / self.total:.0%} "
            f"(95% interval {low:.0%} to {high:.0%})"
        )


@dataclass(frozen=True)
class ReadChange:
    """
    One change of the mixed list and what its readers said.
    """

    origin: Origin
    """
    Where it came from.
    """

    name: str
    """
    Its record number, commit or pull request number.
    """

    lines: int
    """
    How many lines it adds and removes.
    """

    answers: tuple[dict[str, Any], ...]
    """
    Each reader's answer.
    """

    @property
    def is_merged_by_both(self) -> bool:
        """
        Whether every reader would merge it as it is.
        """
        return all(answer["merge"] for answer in self.answers)

    @property
    def is_real(self) -> bool:
        """
        Whether no reader calls its problem unreal.
        """
        return all(answer["real"] for answer in self.answers)

    @property
    def worth(self) -> float:
        """
        The mean worth its readers give it, from 0 to 3.
        """
        return mean(answer["worth"] for answer in self.answers)


@dataclass(frozen=True)
class RawData:
    """
    The experiment's raw data.
    """

    directory: Path
    """
    The directory that holds it.
    """

    def parse(self, name: str) -> Any:
        """
        :param name: A JSON file's path below the directory.
        :return: What it holds.
        """
        return json.loads(TextFile(path=self.directory / name).read())

    @cached_property
    def changes(self) -> list[ReadChange]:
        """
        Every change of the mixed list.
        """
        answers = [
            self.parse(f"readers/{path.name}")
            for path in sorted((self.directory / "readers").glob("*.json"))
        ]
        return [
            ReadChange(
                origin=Origin(entry["origin"]),
                name=entry["name"],
                lines=entry["lines"],
                answers=tuple(given[number] for given in answers if number in given),
            )
            for number, entry in self.parse("key.json").items()
        ]

    @cached_property
    def rounds(self) -> dict[int, dict[str, Any]]:
        """
        The finding of each round, by the round's number.
        """
        records = {
            int(path.stem) - KNOWN_BUGS: self.parse(f"record/{path.name}")
            for path in sorted((self.directory / "record").glob("*.json"))
        }
        return {number: found for number, found in records.items() if number > 0}

    def changes_from(self, origin: Origin) -> list[ReadChange]:
        """
        :return: The changes that came from there.
        """
        return [change for change in self.changes if change.origin is origin]

    def new_changes_from(self, origin: Origin) -> list[ReadChange]:
        """
        :param origin: The loop or the rival.
        :return: Its changes that repeat neither the record nor an open pull request. One
            that is on main because it landed from here is new.
        """
        landed = self.parse("page.json")["landed"] if origin is Origin.LOOP else []
        checks = self.parse(f"{origin}_checks.json")
        return [
            change
            for change in self.changes_from(origin)
            if change.name in landed or not checks[change.name]
        ]


def share_of(answers: Iterable[bool]) -> Share:
    """
    :return: How many of the answers are yes.
    """
    listed = list(answers)
    return Share(count=sum(listed), total=len(listed))


def print_readers(data: RawData) -> None:
    """
    Print what the readers said about each origin.
    """
    for origin in Origin:
        changes = data.changes_from(origin)
        print(f"{origin}: {len(changes)} changes")
        print(
            "  both would merge",
            share_of(change.is_merged_by_both for change in changes),
        )
        print("  called real by both", share_of(change.is_real for change in changes))
        print(f"  mean worth {mean(change.worth for change in changes):.2f}")
        print(f"  mean lines {mean(change.lines for change in changes):.0f}")
    pairs = [change.answers for change in data.changes]
    print(
        "readers agree on merging:",
        share_of(a["merge"] == b["merge"] for a, b in pairs),
    )


def print_rounds(data: RawData) -> None:
    """
    Print how many findings were kept or wasted, and how worth moves over the rounds.
    """
    read = {
        int(change.name) - KNOWN_BUGS: change
        for change in data.changes_from(Origin.LOOP)
    }
    new = {
        int(change.name) - KNOWN_BUGS for change in data.new_changes_from(Origin.LOOP)
    }
    print("rounds:", len(data.rounds), "kept:", len(read))
    print("states:", [found["state"] for found in data.rounds.values()])
    print(
        "wasted:",
        share_of(
            found["state"] == FindingState.REFUSED
            or (number in read and not (number in new and read[number].is_real))
            for number, found in data.rounds.items()
        ),
    )
    middle = len(data.rounds) // 2
    halves = {
        "first half": [read[number] for number in read if number <= middle],
        "second half": [read[number] for number in read if number > middle],
    }
    kinds = {
        kind: [read[number] for number in read if data.rounds[number]["kind"] == kind]
        for kind in ("defect", "capability")
    }
    for name, changes in (halves | kinds).items():
        print(
            f"{name}: {len(changes)} kept, mean worth",
            f"{mean(change.worth for change in changes):.2f}, mean lines",
            f"{mean(change.lines for change in changes):.0f}, both would merge",
            share_of(change.is_merged_by_both for change in changes),
        )


def print_rival_checks(data: RawData) -> None:
    """
    Print how many of the rival's compared commits were on record or in work.
    """
    new = data.new_changes_from(Origin.RIVAL)
    print(
        "rival, wasted:",
        share_of(
            change not in new or not change.is_real
            for change in data.changes_from(Origin.RIVAL)
        ),
    )


def print_unchecked_pairs(data: RawData) -> None:
    """
    Print on how many open pull requests the loop's tests did not even load.
    """
    pairs = data.parse("loop_pairs.json")
    for conflicts in (True, False):
        statuses = [
            pair["pytest_status"] for pair in pairs if pair["conflicts"] is conflicts
        ]
        print(
            "pull requests conflicting with main:" if conflicts else "others:",
            "tests did not load on",
            share_of(status != PytestExitStatus.TESTS_FAILED for status in statuses),
        )


def print_costs(data: RawData) -> None:
    """
    Print the tokens and minutes of the agents for each kept change.
    """
    costs = data.parse("costs.json")
    for origin in (Origin.KNOWN, Origin.LOOP, Origin.RIVAL):
        rows = [row for row in costs if row["origin"] == origin]
        changes = data.changes_from(origin)
        tokens = sum(row["tokens"] for row in rows)
        minutes = sum(row["minutes"] for row in rows)
        merged = sum(change.is_merged_by_both for change in changes)
        print(
            f"{origin}: {tokens:,} tokens, {minutes:.0f} minutes;",
            f"for each change {tokens / len(changes):,.0f} tokens and",
            f"{minutes / len(changes):.1f} minutes;",
            f"for each both would merge {tokens / max(merged, 1):,.0f} tokens",
        )
        if origin is Origin.KNOWN:
            continue
        new = data.new_changes_from(origin)
        mergeable = sum(change.is_merged_by_both for change in new)
        print(
            f"  new ones: {len(new)}, both would merge {mergeable};",
            f"for each of these {tokens / mergeable:,.0f} tokens;",
            f"mean worth {mean(change.worth for change in new):.2f};",
            f"for each point of worth {tokens / sum(c.worth for c in new):,.0f} tokens",
        )


if __name__ == "__main__":
    raw_data = RawData(directory=DATA)
    print_readers(raw_data)
    print_rounds(raw_data)
    print_rival_checks(raw_data)
    print_unchecked_pairs(raw_data)
    print_costs(raw_data)
