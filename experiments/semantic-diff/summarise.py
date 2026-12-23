"""
Adds up the measured pull requests into the numbers of the report.

``python summarise.py <directory of measurements> <file to write>``, with the harmless-
edits experiment's directory on the import path.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from measure import MeasuredAction, MeasuredPullRequest
from semantic_diff.action import Family

# %% groups


class Group(StrEnum):
    """
    The three groups the sample is drawn from.
    """

    BASSTLER = "KAOS-public/basstler"
    """
    This repository.
    """

    LARGE_PROJECT = "cram2/cognitive_robot_abstract_machine"
    """
    The other project ten pull requests come from.
    """

    OTHERS = "20 other projects"
    """
    The projects with one to three pull requests each.
    """

    @classmethod
    def of_project(cls, project: str) -> Group:
        """
        :param project: A repository as ``owner/name``.
        :return: Its group.
        """
        return cls(project) if project in set(cls) else cls.OTHERS


# %% a number over the pull requests


class Spread(ValidatedJSONModel):
    """
    One number over many pull requests, each counting once.
    """

    median: float
    """
    The median.
    """

    median_from: float
    """
    The lower end of the median's 95% interval.
    """

    median_to: float
    """
    The upper end of the median's 95% interval.
    """

    first_quartile: float
    """
    A quarter of the pull requests are at or below it.
    """

    third_quartile: float
    """
    A quarter of the pull requests are at or above it.
    """

    lowest: float
    """
    The lowest.
    """

    highest: float
    """
    The highest.
    """

    count: int
    """
    How many pull requests have the number.
    """


@dataclass(frozen=True)
class MeasuredSample:
    """
    Every measured pull request.
    """

    pull_requests: tuple[MeasuredPullRequest, ...]
    """
    The pull requests, ordered by name.
    """

    draw_count: int = 10_000
    """
    How many bootstrap draws an interval rests on.
    """

    seed: int = 20261224
    """
    The seed of those draws.
    """

    @cached_property
    def by_group(self) -> dict[Group, MeasuredSample]:
        """
        The pull requests of each group.
        """
        groups = defaultdict(list)
        for one in self.pull_requests:
            groups[Group.of_project(one.project)].append(one)
        return {
            group: MeasuredSample(tuple(groups[group]), self.draw_count, self.seed)
            for group in Group
            if groups[group]
        }

    def spread(
        self, number: Callable[[MeasuredPullRequest], float | None]
    ) -> Spread | None:
        """
        :param number: The number of one pull request, ``None`` where it has none.
        :return: The number over all of them, the interval drawn within the groups.
        """
        groups = [
            [found for one in group.pull_requests if (found := number(one)) is not None]
            for group in self.by_group.values()
        ]
        values = [value for group in groups for value in group]
        if not values:
            return None
        generator = random.Random(self.seed)
        medians = sorted(
            statistics.median(
                value
                for group in groups
                if group
                for value in generator.choices(group, k=len(group))
            )
            for _ in range(self.draw_count)
        )
        first, _, third = (
            statistics.quantiles(values, n=4, method="inclusive")
            if len(values) > 1
            else values * 3
        )
        return Spread(
            *(
                round(one, 4)
                for one in (
                    statistics.median(values),
                    medians[int(0.025 * self.draw_count)],
                    medians[int(0.975 * self.draw_count) - 1],
                    first,
                    third,
                    min(values),
                    max(values),
                )
            ),
            len(values),
        )


# %% the numbers of one pull request


def explained_share(
    pull_request: MeasuredPullRequest,
    counts: Callable[[MeasuredAction], bool] = lambda action: True,
) -> float | None:
    """
    :param pull_request: A pull request.
    :param counts: Which of its actions count.
    :return: The share of its changed lines those actions explain, never below zero;
        ``None`` when it changes no Python line.
    """
    if not pull_request.changed_line_count:
        return None
    if not pull_request.is_valid:
        return 0.0
    explained = sum(
        action.line_count for action in pull_request.actions if counts(action)
    )
    return max(0.0, explained / pull_request.changed_line_count)


def explained_share_with_blank(pull_request: MeasuredPullRequest) -> float | None:
    """
    :param pull_request: A pull request.
    :return: The share explained when lines of only white space count too.
    """
    whole = pull_request.changed_line_count_with_blank
    if not whole:
        return None
    if not pull_request.is_valid:
        return 0.0
    return max(0.0, 1 - pull_request.left_line_count_with_blank / whole)


def items_per_hunk(pull_request: MeasuredPullRequest) -> float | None:
    """
    :param pull_request: A pull request.
    :return: How many items the list has for each hunk of the line diff.
    """
    if not pull_request.hunk_count:
        return None
    return pull_request.item_count / pull_request.hunk_count


SHARES: dict[str, Callable[[MeasuredPullRequest], float | None]] = {
    "explained": explained_share,
    "explained, reorganising only": lambda one: explained_share(
        one, lambda action: action.family is Family.REORGANISING
    ),
    "explained, new or changed behaviour only": lambda one: explained_share(
        one, lambda action: action.family is Family.BEHAVIOUR
    ),
    "explained, sentence at most half as long as its lines": lambda one: (
        explained_share(one, lambda action: action.is_shorter_than_its_lines)
    ),
    "explained, without removed definitions and files": lambda one: explained_share(
        one, lambda action: not action.is_removal
    ),
    "explained, blank lines counted": explained_share_with_blank,
    "actions": lambda one: len(one.actions),
    "hunks left": lambda one: one.left_hunk_count,
    "items with the list": lambda one: one.item_count,
    "hunks of the line diff": lambda one: one.hunk_count,
    "items for each hunk of the line diff": items_per_hunk,
    "seconds": lambda one: one.seconds,
    "changed lines": lambda one: one.changed_line_count,
}
"""
Every number taken of one pull request, by what the summary calls it.
"""


# %% the summary


@dataclass(frozen=True)
class Summary:
    """
    The numbers of the report.
    """

    sample: MeasuredSample
    """
    What they are taken from.
    """

    @property
    def record(self) -> dict[str, object]:
        """
        The numbers as JSON.
        """
        every = self.sample.pull_requests
        actions = [action for one in every for action in one.actions]
        lines = sum(one.changed_line_count for one in every)
        return {
            "pull requests": len(every),
            "projects": len({one.project for one in every}),
            "crashes": [one.identifier for one in every if one.is_crash],
            "head not reproduced": [
                one.identifier for one in every if not one.is_reproduced
            ],
            "lines counted otherwise by git in the repository": [
                one.identifier
                for one in every
                if one.line_count_in_repository != one.changed_line_count_with_blank
            ],
            "at least a third explained": sum(
                (explained_share(one) or 0) >= 1 / 3 for one in every
            ),
            "nothing explained": sum(not explained_share(one) for one in every),
            "fewer items than hunks": sum(
                one.item_count < one.hunk_count for one in every
            ),
            "more items than hunks": sum(
                one.item_count > one.hunk_count for one in every
            ),
            "per pull request": self.spreads(self.sample),
            "per group": {
                group: self.spreads(sample)
                for group, sample in self.sample.by_group.items()
            },
            "all pull requests as one": {
                "changed lines": lines,
                "share explained": round(
                    1 - sum(one.left_line_count for one in every) / lines, 4
                ),
                "actions": len(actions),
                "hunks left": sum(one.left_hunk_count for one in every),
                "hunks of the line diff": sum(one.hunk_count for one in every),
            },
            "actions by kind": {
                kind: {
                    "actions": sum(action.kind == kind for action in actions),
                    "lines": sum(
                        action.line_count for action in actions if action.kind == kind
                    ),
                }
                for kind, _ in Counter(action.kind for action in actions).most_common()
            },
            "actions by effect": Counter(action.effect for action in actions),
            "lines left by reason": self.left_by_reason(),
            "possible matches": sum(one.possible_match_count for one in every),
        }

    @staticmethod
    def spreads(sample: MeasuredSample) -> dict[str, dict[str, float] | None]:
        """
        :param sample: Some pull requests.
        :return: Every number over them.
        """
        found = {name: sample.spread(number) for name, number in SHARES.items()}
        return {
            name: spread.to_json() if spread else None for name, spread in found.items()
        }

    def left_by_reason(self) -> dict[str, dict[str, float]]:
        """
        :return: For each reason a line is left, how many there are, and the mean over the
            pull requests of their share of the changed lines.
        """
        return dict(self.found_reasons())

    def found_reasons(self) -> Iterator[tuple[str, dict[str, float]]]:
        """
        :return: Each reason with its numbers.
        """
        every = [one for one in self.sample.pull_requests if one.changed_line_count]
        reasons = {(left.reason, left.is_test) for one in every for left in one.left}
        for reason, is_test in sorted(reasons):
            counts = [
                sum(
                    left.line_count
                    for left in one.left
                    if (left.reason, left.is_test) == (reason, is_test)
                )
                for one in every
            ]
            shares = [
                count / one.changed_line_count
                for count, one in zip(counts, every, strict=True)
            ]
            yield (
                f"{reason}, {'tests' if is_test else 'no tests'}",
                {
                    "lines": sum(counts),
                    "mean share": round(statistics.fmean(shares), 4),
                },
            )


if __name__ == "__main__":
    measurements, summary_path = map(Path, sys.argv[1:])
    sample = MeasuredSample(tuple(MeasuredPullRequest.all_in(measurements)))
    text = json.dumps(Summary(sample).record, indent=1, ensure_ascii=False)
    TextFile(summary_path).write(text + "\n")
    print(text)
