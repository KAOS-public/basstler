"""
Count how early the repaired functions stand in every order of reading.

``python measure.py {older|newer|newer-uncut} <results folder>``
"""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from typing import Any

from records import ChangedFunction, PullRequest, RepairedFunction

from basstler.text_file import TextFile

READ_SHARE = 0.3
"""The share of the changed lines that is read."""


@dataclass(frozen=True)
class Ranking:
    """An order of reading the functions of a pull request."""

    parts: tuple[Callable[[ChangedFunction], float], ...]
    """What is smaller the earlier a function is read; of several, the places are averaged."""

    def order(self, functions: tuple[ChangedFunction, ...]) -> list[int]:
        """:return: The places of the functions in the diff, in the order of reading."""
        average_places = [0.0] * len(functions)
        for part in self.parts:
            values = [part(it) for it in functions]
            for index, value in enumerate(values):
                average_places[index] += sum(it < value for it in values)
                average_places[index] += sum(it == value for it in values) / 2
        return sorted(range(len(functions)), key=average_places.__getitem__)


def complexity(function: ChangedFunction) -> float:
    """:return: The most complex function as the smallest number."""
    return -function.complexity


def file_repairs(function: ChangedFunction) -> float:
    """:return: The function of the most repaired file as the smallest number."""
    return -function.file_repairs


def reached_by_tests(function: ChangedFunction) -> float:
    """:return: A function the pull request's tests do not reach as the smallest number."""
    return function.is_reached


RANKINGS = {
    "a diff": Ranking(()),
    "c smallest": Ranking((lambda it: it.line_count,)),
    "d largest": Ranking((lambda it: -it.line_count,)),
    "e complex": Ranking((complexity,)),
    "f untested": Ranking((reached_by_tests,)),
    "g repaired files": Ranking((file_repairs,)),
    "h1 complex, repaired files": Ranking((complexity, file_repairs)),
    "h2 h1, untested": Ranking((complexity, file_repairs, reached_by_tests)),
    "h3 complex per line": Ranking((lambda it: -it.complexity / it.changed_lines,)),
    "h4 new, then complex": Ranking((lambda it: (not it.is_new, -it.complexity),)),
}
"""Every ranking but chance, by its letter and name."""

CHANCE = "b chance"
"""The name of the average over shuffled orders."""


@dataclass(frozen=True)
class ReadPullRequest:
    """A pull request with the functions that were repaired later."""

    functions: tuple[ChangedFunction, ...]
    """Its ranked functions in the order of the diff."""
    repaired: tuple[int, ...]
    """The places of the repaired ones."""

    @property
    def size(self) -> int:
        """:return: Its changed lines."""
        return sum(it.changed_lines for it in self.functions)

    def shares_read(self, order: list[int]) -> list[float]:
        """:return: The share read of each function when the reader's time ends."""
        left = READ_SHARE * self.size
        shares = [0.0] * len(order)
        for place in order:
            lines = self.functions[place].changed_lines
            shares[place] = min(1.0, left / lines)
            left = max(0.0, left - lines)
        return shares

    @property
    def most_reachable(self) -> float:
        """
        :return: How many repaired functions somebody who knows them all reaches.
        """
        shortest = sorted(
            self.repaired, key=lambda it: self.functions[it].changed_lines
        )
        others = set(range(len(self.functions))) - set(shortest)
        shares = self.shares_read([*shortest, *others])
        return sum(shares[it] for it in shortest)

    def reached(self, *, wholly: bool = False) -> dict[str, float]:
        """
        :param wholly: Whether only functions read to their end count.
        :return: How many repaired functions each ranking reaches.
        """
        shuffler = random.Random(self.size)
        places = list(range(len(self.functions)))
        orders = [shuffler.sample(places, len(places)) for _ in range(1000)]
        by_order = {
            name: self.shares_read(it.order(self.functions))
            for name, it in RANKINGS.items()
        }
        drawn = list(zip(*map(self.shares_read, orders), strict=True))
        return {
            name: sum(shares[it] // 1 if wholly else shares[it] for it in self.repaired)
            for name, shares in by_order.items()
        } | {
            CHANCE: sum(
                sum(share // 1 if wholly else share for share in drawn[it])
                / len(orders)
                for it in self.repaired
            )
        }


@dataclass(frozen=True)
class Measurement:
    """The rankings counted on some pull requests."""

    pull_requests: list[ReadPullRequest]
    """The pull requests that have a repaired function."""

    def numbers(self, *, wholly: bool = False) -> dict[str, float]:
        """:return: The percentage of the repaired functions each ranking reaches."""
        return self.percentages(
            [it.reached(wholly=wholly) for it in self.pull_requests]
        )

    def percentages(self, reached: list[dict[str, float]]) -> dict[str, float]:
        """:param reached: What :meth:`ReadPullRequest.reached` gives for each."""
        total = sum(len(it.repaired) for it in self.pull_requests)
        return {
            name: 100 * sum(it[name] for it in reached) / total
            for name in sorted(reached[0])
        }

    def intervals(self, pairs: list[tuple[str, str]]) -> dict[str, tuple[float, float]]:
        """
        :param pairs: Rankings to subtract, the second from the first.
        :return: The 95% interval of every ranking and of every difference.
        """
        reached = [it.reached() for it in self.pull_requests]
        weights = [len(it.repaired) for it in self.pull_requests]
        shuffler = random.Random(1)
        drawn: dict[str, list[float]] = {}
        for _ in range(10_000):
            places = shuffler.choices(range(len(reached)), k=len(reached))
            total = sum(weights[it] for it in places)
            number = {
                name: 100 * sum(reached[it][name] for it in places) / total
                for name in reached[0]
            }
            for first, second in pairs:
                number[f"{first} - {second}"] = number[first] - number[second]
            for name, value in number.items():
                drawn.setdefault(name, []).append(value)
        return {
            name: (sorted(values)[250], sorted(values)[9749])
            for name, values in sorted(drawn.items())
        }

    def thirds(self) -> list[dict[str, float]]:
        """:return: The numbers of the small, the middle and the large pull requests."""
        ordered = sorted(self.pull_requests, key=lambda it: it.size)
        cuts = [round(len(ordered) * it / 3) for it in range(4)]
        return [
            Measurement(ordered[start:end]).numbers()
            for start, end in zip(cuts, cuts[1:], strict=False)
        ]

    def swapped(self, *, by_line: bool) -> dict[str, float]:
        """
        :param by_line: Whether a function is drawn as often as it has changed lines.
        :return: The numbers when the repaired functions are drawn at random.
        """
        shuffler = random.Random(2)
        drawn = [
            replace(
                it, repaired=tuple(shuffler.choices(range(len(lines)), lines, k=1000))
            )
            for it in self.pull_requests
            for lines in [[f.changed_lines if by_line else 1 for f in it.functions]]
        ]
        reached = [
            {
                name: value * len(real.repaired) / 1000
                for name, value in it.reached().items()
            }
            for it, real in zip(drawn, self.pull_requests, strict=True)
        ]
        return self.percentages(reached)

    def report(self, *, compared: list[tuple[str, str]]) -> dict[str, Any]:
        """:param compared: The rankings whose difference gets an interval."""
        return {
            "pull requests": len(self.pull_requests),
            "repaired functions": sum(len(it.repaired) for it in self.pull_requests),
            "numbers": self.numbers(),
            "reached by somebody who knows them all": 100
            * sum(it.most_reachable for it in self.pull_requests)
            / sum(len(it.repaired) for it in self.pull_requests),
            "intervals": self.intervals(compared),
            "wholly read": self.numbers(wholly=True),
            "thirds by size": self.thirds(),
            "repaired functions in its largest pull request": max(
                len(it.repaired) for it in self.pull_requests
            ),
            "labels swapped by line": self.swapped(by_line=True),
            "labels swapped by function": self.swapped(by_line=False),
        }


def measured(
    folder: Path, *, least_functions: int = 2
) -> tuple[dict[str, list[ReadPullRequest]], int]:
    """
    :param folder: Where the pull requests and the repaired functions are stored.
    :param least_functions: How many ranked functions a pull request has at least.
    :return: The older half, the newer half and the newer half with those too young, and
        the cut for them.
    """
    repaired = RepairedFunction.read_all(folder / "repaired.jsonl")
    every = PullRequest.read_all(folder / "pull_requests.jsonl")
    ranked = [it for it in every if it.functions]
    middle = ranked[len(ranked) // 2].order
    cut = median(it.first_repair - it.writer for it in repaired if it.writer < middle)
    places: dict[int, list[int]] = {}
    for it in repaired:
        places.setdefault(it.writer, []).append(it.position)
    halves = {"older": [], "newer": [], "newer-uncut": []}
    for it in ranked:
        if it.order not in places or len(it.functions) < least_functions:
            continue
        read = ReadPullRequest(it.functions, tuple(places[it.order]))
        halves["older" if it.order < middle else "newer-uncut"].append(read)
        if it.order >= middle and len(every) - 1 - it.order >= cut:
            halves["newer"].append(read)
    return halves, cut


if __name__ == "__main__":
    half, folder = sys.argv[1], Path(sys.argv[2])
    halves, cut = measured(folder)
    pairs = [
        (first, second)
        for first in RANKINGS
        if first[0] in "efgh"
        for second in (CHANCE, "a diff", "c smallest", "d largest")
    ]
    kept, _ = measured(folder, least_functions=1)
    report = {
        "merges that make a pull request old enough": cut,
        **Measurement(halves[half]).report(compared=pairs),
        "pull requests with one function kept": Measurement(kept[half]).numbers(),
    }
    text = json.dumps(report, indent=1)
    TextFile(path=folder / f"{half}.json").write(text=f"{text}\n")
