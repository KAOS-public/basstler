"""
Computes every number of the report from the results of ``measure.py``.

Usage:
    python experiments/behaviour-diff/summary.py experiments/behaviour-diff/results
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

LEFT_OUT = 523
"""
The pull request that is in no total.
"""

ENOUGH_CALLS = 3
"""
How many calls that did the same are enough, as the protocol fixes it.
"""

SOURCES = {"A": "both runs", "B": "replay", "C": "made-up inputs"}
"""
The ways of getting calls.
"""

# %% counting


@dataclass(frozen=True)
class Share:
    """
    How many of some things are of a kind.
    """

    counted: int
    """
    How many are.
    """

    total: int
    """
    How many there are.
    """

    @classmethod
    def of(cls, things: Iterable[Any], is_counted: Callable[[Any], bool]) -> Share:
        """
        :return: The share of *things* that *is_counted* holds for.
        """
        held = [is_counted(each) for each in things]
        return cls(sum(held), len(held))

    def interval(self, deviations: float = 1.96) -> tuple[float, float]:
        """
        :return: The 95% Wilson interval of the share.
        """
        if not self.total:
            return (0.0, 1.0)
        share, total = self.counted / self.total, self.total
        square = deviations**2
        middle = share + square / (2 * total)
        spread = (
            deviations * (share * (1 - share) / total + square / (4 * total**2)) ** 0.5
        )
        return tuple(
            (middle + sign * spread) / (1 + square / total) for sign in (-1, 1)
        )

    def __str__(self) -> str:
        if not self.total:
            return "0 of 0"
        low, high = self.interval()
        return (
            f"{self.counted} of {self.total} = {self.counted / self.total:.0%} "
            f"({low:.0%} to {high:.0%})"
        )


# %% reading the results


def source_counts(section: dict[str, Any], letter: str) -> dict[str, Any]:
    """
    :return: What one way of getting calls came to for one function.
    """
    return next(each for each in section["sources"] if each["source"] == letter)


def shows_difference(section: dict[str, Any] | None, letter: str) -> bool:
    """
    :return: Whether one way of getting calls shows a difference.
    """
    return (
        section is not None
        and source_counts(section, letter)["counts"]["different"] > 0
    )


def says_something(section: dict[str, Any], letter: str) -> bool:
    """
    :return: Whether one way alone shows a difference, or enough calls doing the same.
    """
    counts = source_counts(section, letter)["counts"]
    return counts["different"] > 0 or counts["same"] >= ENOUGH_CALLS


def is_covered(section: dict[str, Any]) -> bool:
    """
    :return: Whether the page says something about a function, as measure 1 counts it.
    """
    return (
        section["verdict"] == "does something else"
        or section["same_calls"] >= ENOUGH_CALLS
    )


@dataclass(frozen=True)
class Results:
    """
    The documents ``measure.py`` wrote.
    """

    directory: Path
    """
    Their directory.
    """

    def documents(self, pattern: str) -> dict[str, dict[str, Any]]:
        """
        :return: The documents matching a pattern, by name, #523 left out.
        """
        return {
            path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(self.directory.glob(pattern))
            if str(LEFT_OUT) not in path.stem.split("-")
        }

    @cached_property
    def pull_requests(self) -> dict[str, dict[str, Any]]:
        """
        The comparisons of the pull requests.
        """
        return self.documents("pull-request-*.json")

    @cached_property
    def functions(self) -> list[dict[str, Any]]:
        """
        The changed functions of all pull requests.
        """
        return [
            each
            for document in self.pull_requests.values()
            for each in document["functions"]
        ]

    @cached_property
    def planted(self) -> list[dict[str, Any]]:
        """
        The planted changes, each with what the existing tests do.
        """
        tests = self.documents("tests-of-planted/*.json")
        nearby = self.documents("nearby-tests-of-planted/*.json")
        return [
            {**each, "name": name, "tests": tests.get(name), "nearby": nearby.get(name)}
            for name, each in self.documents("planted/*.json").items()
        ]

    # %% the measures

    def coverage(self) -> Iterator[str]:
        """
        :return: The lines about measure 1.
        """
        functions = self.functions
        yield f"1. page says something: {Share.of(functions, is_covered)}"
        yield f"   verdicts: {dict(Counter(each['verdict'] for each in functions))}"
        for letter, name in SOURCES.items():
            share = Share.of(
                functions, lambda each, way=letter: says_something(each, way)
            )
            yield f"   {letter} ({name}) alone: {share}"
        ran = Share.of(
            [each for each in functions if each["verdict"] == "same on every call"],
            lambda each: each["same_calls_running_the_change"] >= ENOUGH_CALLS,
        )
        yield f"   of those called the same, 3 or more calls ran a changed line: {ran}"
        for name, document in self.pull_requests.items():
            share = Share.of(document["functions"], is_covered)
            yield f"   {name}: {share.counted} of {share.total}"

    def planted_changes(self) -> Iterator[str]:
        """
        :return: The lines about measure 2.
        """
        planted = self.planted

        def is_shown(each: dict[str, Any]) -> bool:
            return each["verdict"] == "does something else"

        def is_caught(each: dict[str, Any]) -> bool:
            return each["tests"]["caught"] or bool(
                each["nearby"] and each["nearby"]["caught"]
            )

        yield f"2. planted changes shown: {Share.of(planted, is_shown)}"
        for letter, name in SOURCES.items():
            share = Share.of(
                planted, lambda each, way=letter: shows_difference(each["section"], way)
            )
            yield f"   {letter} ({name}) alone: {share}"
        rest = [each for each in planted if each["kind"] != "returned value replaced"]
        yield f"   without the returned values replaced by None: {Share.of(rest, is_shown)}"
        for kind in sorted({each["kind"] for each in planted}):
            ones = [each for each in planted if each["kind"] == kind]
            yield f"   {kind}: {Share.of(ones, is_shown)}"
        tested = [each for each in planted if each["tests"] is not None]
        known = Share.of(tested, lambda each: each["tests"]["caught"])
        yield f"   caught by the tests found calling the function: {known}"
        yield f"   caught by them or the test files near it: {Share.of(tested, is_caught)}"
        checked = Counter(
            each["nearby"] is not None for each in tested if not each["tests"]["caught"]
        )
        yield f"   of those not caught, held against files near them: {checked[True]}, not: {checked[False]}"
        both = Counter((is_shown(each), is_caught(each)) for each in tested)
        yield (
            f"   shown and caught {both[True, True]}, only shown {both[True, False]}, "
            f"only caught {both[False, True]}, neither {both[False, False]}"
        )
        for each in planted:
            if not is_shown(each):
                yield f"      missed: {each['name']} {each['kind']} in {each['function']}"
        hidden = Share.of(
            [each for each in planted if not is_shown(each) and each["section"]],
            lambda each: any(
                source["hidden_as_noise"] for source in each["section"]["sources"]
            ),
        )
        yield f"   missed ones where something was hidden as noise: {hidden}"

    def false_differences(self) -> Iterator[str]:
        """
        :return: The lines about measure 3.
        """
        planted = [
            {**each, "kind": document["kinds"][each["name"]]}
            for document in self.documents("harmless-*.json").values()
            for each in document["functions"]
        ]
        natural = []
        for name, document in self.documents("natural-*.json").items():
            unchanged = set(document["unchanged"])
            natural.extend(
                {**each, "pull_request": name}
                for each in document["functions"]
                if each["name"] in unchanged
            )

        def is_different(each: dict[str, Any]) -> bool:
            return each["verdict"] == "does something else"

        def was_run(each: dict[str, Any]) -> bool:
            return any(sum(way["counts"].values()) for way in each["sources"])

        for name, ones in (
            ("edited without effect", planted),
            ("moved or reformatted by the pull requests", natural),
        ):
            run = [each for each in ones if was_run(each)]
            yield f"3. {name}, all: {Share.of(ones, is_different)}"
            yield f"   those a call reached: {Share.of(run, is_different)}"
            for each in filter(is_different, ones):
                yield f"      {each.get('kind', each.get('pull_request'))}: {each['name']}"

    def times(self) -> Iterator[str]:
        """
        :return: The lines about measure 4.
        """
        documents = self.pull_requests
        seconds = {name: each["total_seconds"] for name, each in documents.items()}
        ordered = sorted(seconds.values())
        yield f"4. under ten minutes: {Share.of(ordered, lambda each: each < 600)}"
        yield (
            f"   median {ordered[len(ordered) // 2]:.0f} s, longest {ordered[-1]:.0f} s"
        )
        for name, document in documents.items():
            yield (
                f"   {name}: {document['total_seconds']:.0f} s with "
                f"{document['processes']} processes, load {document['load_before'][0]:.1f}"
                f" to {document['load_after'][0]:.1f}"
            )

    def lines(self) -> Iterator[str]:
        """
        :return: Every line of the summary.
        """
        yield from self.coverage()
        yield from self.planted_changes()
        yield from self.false_differences()
        yield from self.times()


if __name__ == "__main__":
    print("\n".join(Results(Path(sys.argv[1])).lines()))
