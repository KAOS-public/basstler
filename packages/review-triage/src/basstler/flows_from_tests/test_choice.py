"""
Choosing the few tests whose flows show a change best.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property

from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import CallStep, RecordedTest
from basstler.flows_from_tests.changed_functions import FunctionCatalog

# %% where a test enters


class EntryHeight(IntEnum):
    """
    How high up a test enters the repository's code, the highest first.
    """

    PROGRAM = 0
    """
    It starts a program, as a user or a hook does.
    """

    COMMAND = 1
    """
    It calls a function that is a command of a command line.
    """

    TOP = 2
    """
    It calls a public function nothing else of the repository was seen to call.
    """

    PUBLIC = 3
    """
    It calls a public function other functions call too.
    """

    INTERNAL = 4
    """
    It calls a private function, or runs the code only to prepare the test.
    """


# %% what is known of every test


@dataclass(frozen=True, kw_only=True)
class ObservedCalls:
    """
    Who calls and who reaches each function, as far as a set of tests shows.
    """

    tests: tuple[RecordedTest, ...]
    """
    The tests.
    """

    catalog: FunctionCatalog
    """
    The functions they can run.
    """

    @cached_property
    def callers(self) -> Mapping[str, Counter[str]]:
        """
        How many tests saw each function called by each other function, by the name of
        the function called.
        """
        callers: dict[str, Counter[str]] = {}
        for test in self.tests:
            pairs = {
                (child.name, step.name)
                for step in test.tree.walk()
                if step.kind is StepKind.FUNCTION
                for child in step.children
                if child.kind is StepKind.FUNCTION and child.name != step.name
            }
            for called, caller in pairs:
                callers.setdefault(called, Counter())[caller] += 1
        return callers

    def entries_reaching(self, *, recorded_name: str) -> Counter[str]:
        """
        :return: How many tests reach the function through each program or command.
        """
        return Counter(
            entry
            for test in self.tests
            for entry in {
                entry.name
                for entry in test.tree.children
                if recorded_name in entry.functions
                and self.height_of(entry=entry) <= EntryHeight.COMMAND
            }
        )

    def height_of(self, *, entry: CallStep) -> EntryHeight:
        """
        :param entry: What a test itself starts or calls.
        :return: How high up it is.
        """
        if entry.kind is StepKind.PROGRAM:
            return EntryHeight.PROGRAM
        if entry.kind is not StepKind.FUNCTION:
            return EntryHeight.INTERNAL
        function = self.catalog.function(recorded_name=entry.name)
        name = entry.name.rpartition("::")[2].rpartition(".")[2]
        if (function is not None and function.is_command) or name == "main":
            return EntryHeight.COMMAND
        if name.startswith("_"):
            return EntryHeight.INTERNAL
        if entry.name not in self.callers:
            return EntryHeight.TOP
        return EntryHeight.PUBLIC


# %% one candidate


@dataclass(frozen=True, kw_only=True)
class CandidateTest:
    """
    A test that runs at least one changed function.
    """

    identifier: str
    """
    The test's identifier.
    """

    heights: Mapping[str, EntryHeight]
    """
    The changed functions it runs, each with the highest entry that reaches it.
    """

    step_count: int
    """
    How many steps its tree has.
    """

    @classmethod
    def of_test(
        cls,
        *,
        test: RecordedTest,
        changed_names: frozenset[str],
        observed: ObservedCalls,
    ) -> CandidateTest:
        """
        :param changed_names: The changed functions, as call trees name them.
        :return: What *test* offers for showing them.
        """
        heights: dict[str, EntryHeight] = {}
        for entry in test.tree.children:
            reached = entry.functions & changed_names
            if not reached:
                continue
            height = observed.height_of(entry=entry)
            for name in reached:
                heights[name] = min(height, heights.get(name, height))
        return cls(
            identifier=test.identifier,
            heights=heights,
            step_count=sum(1 for _ in test.tree.walk()),
        )

    def newly_reached(self, *, remaining: frozenset[str]) -> frozenset[str]:
        """
        :return: Those of *remaining* it runs.
        """
        return remaining & self.heights.keys()

    def entry_height(self, *, remaining: frozenset[str]) -> EntryHeight:
        """
        :return: The highest entry through which it runs one of *remaining*.
        """
        return min(self.heights[name] for name in self.newly_reached(remaining=remaining))


# %% the ways of choosing


@dataclass(frozen=True, kw_only=True)
class TestChoice(ABC):
    """
    A way of choosing the tests whose flows are drawn.
    """

    __test__ = False

    most_flows: int = 5
    """
    How many tests are chosen at most.
    """

    @abstractmethod
    def preference(
        self, *, candidate: CandidateTest, remaining: frozenset[str]
    ) -> tuple[int, int]:
        """
        :param remaining: The changed functions no chosen test runs yet.
        :return: What decides between candidates, the smallest being chosen.
        """

    def chosen(
        self, *, candidates: Iterable[CandidateTest]
    ) -> tuple[CandidateTest, ...]:
        """
        :return: The tests chosen, in the order they were, each running a changed
            function none before it runs; the smaller tree and then the name decide
            between equals.
        """
        waiting = list(candidates)
        remaining = frozenset().union(*(each.heights for each in waiting))
        chosen: list[CandidateTest] = []
        while remaining and len(chosen) < self.most_flows:
            best = min(
                (each for each in waiting if each.newly_reached(remaining=remaining)),
                key=lambda each: (
                    *self.preference(candidate=each, remaining=remaining),
                    each.step_count,
                    each.identifier,
                ),
            )
            chosen.append(best)
            remaining -= best.heights.keys()
        return tuple(chosen)


class CoverageFirst(TestChoice):
    """
    Prefers the test that runs most changed functions not shown yet.
    """

    def preference(
        self, *, candidate: CandidateTest, remaining: frozenset[str]
    ) -> tuple[int, int]:
        return (
            -len(candidate.newly_reached(remaining=remaining)),
            candidate.entry_height(remaining=remaining),
        )


class EntryFirst(TestChoice):
    """
    Prefers the test that enters highest up.
    """

    def preference(
        self, *, candidate: CandidateTest, remaining: frozenset[str]
    ) -> tuple[int, int]:
        return (
            candidate.entry_height(remaining=remaining),
            -len(candidate.newly_reached(remaining=remaining)),
        )
