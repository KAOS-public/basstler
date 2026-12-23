"""
Trying deliberate breaks: which tests can notice one, and whether any does.
"""

from __future__ import annotations

import difflib
import os
import time
from collections.abc import Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from queue import Queue

from basstler.claims.breaks import BreakChoice, BreakKind, CodeBreak
from basstler.claims.document import BreakResult, BreakVerdict
from basstler.claims.source_change import ChangedCode
from basstler.claims.suite_run import (
    CodeLine,
    ProbeSettings,
    SuiteCheckout,
    SuiteResult,
    TestFiles,
)
from basstler.text_file import TextFile

FIRST_BROKEN_TIME = 2_000_000_000
"""
The modification time given to the first broken file, later than any real one, so
Python never takes a compiled file of another version for it.
"""

# %% the breaks of a change


@dataclass(frozen=True, kw_only=True)
class ChosenBreak:
    """
    A break with the ways of choosing that make it.
    """

    code_break: CodeBreak
    """
    The break.
    """

    code: ChangedCode
    """
    The file it breaks.
    """

    ways: tuple[BreakChoice, ...]
    """
    The ways of choosing that make it.
    """

    @classmethod
    def all_of(
        cls, *, files: Iterable[ChangedCode], ways: Iterable[BreakChoice]
    ) -> tuple[ChosenBreak, ...]:
        """
        :return: The breaks of *files* made by any of *ways*, each once, one of every
            function before the second of any, and the edits undone last.
        """
        places: dict[tuple[PurePosixPath, int, int, str], ChosenBreak] = {}
        for code in files:
            for way in ways:
                for one in way.breaks_of(code=code):
                    place = (one.path, one.start, one.end, one.replacement)
                    earlier = places.get(place)
                    places[place] = cls(
                        code_break=earlier.code_break if earlier else one,
                        code=code,
                        ways=(*(earlier.ways if earlier else ()), way),
                    )
        turns: dict[tuple[PurePosixPath, str], int] = {}
        ordered = []
        for position, chosen in enumerate(places.values()):
            function = (chosen.code_break.path, chosen.code_break.function)
            turns[function] = turns.get(function, 0) + 1
            is_undoing = chosen.code_break.kind is BreakKind.UNDONE
            ordered.append((is_undoing, turns[function], position, chosen))
        return tuple(chosen for *_, chosen in sorted(ordered, key=lambda one: one[:3]))

    def verdict(self, *, is_noticed: bool, is_every_test: bool) -> BreakVerdict:
        """
        :param is_noticed: Whether a test failed with the break.
        :param is_every_test: Whether every test that could notice was run.
        :return: What that says of the break.
        """
        if is_noticed:
            return BreakVerdict.NOTICED
        if not is_every_test:
            return BreakVerdict.UNSETTLED
        if self.code_break.kind is BreakKind.UNDONE:
            return BreakVerdict.OLD_CODE_PASSES
        return BreakVerdict.UNNOTICED

    def result(
        self,
        *,
        verdict: BreakVerdict,
        noticed_by: str = "",
        tests: int = 0,
        seconds: float = 0.0,
    ) -> BreakResult:
        """
        :return: The break as the document shows it.
        """
        one = self.code_break
        text = self.code.head.text
        broken = one.broken_text(text=text)
        return BreakResult(
            path=one.path.as_posix(),
            line=text.encode("utf-8")[: one.start].count(b"\n") + 1,
            function=one.function,
            kind=one.kind,
            original=one.original,
            replacement=one.replacement,
            ways=tuple(way.value for way in self.ways),
            verdict=verdict,
            noticed_by=noticed_by,
            tests=tests,
            seconds=round(seconds, 2),
            diff="".join(
                list(
                    difflib.unified_diff(
                        text.splitlines(keepends=True),
                        broken.splitlines(keepends=True),
                        n=2,
                    )
                )[2:]
            ),
        )


# %% trying them


@dataclass(frozen=True, kw_only=True)
class TestsForBreak:
    """
    The tests a break is tried on.
    """

    __test__ = False

    tests: tuple[str, ...]
    """
    Their identifiers, the likeliest to notice first.
    """

    is_every_test: bool
    """
    Whether no test that could notice is left out.
    """


@dataclass(frozen=True, kw_only=True)
class BreakTrial:
    """
    Tries breaks in copies of the head.
    """

    checkouts: tuple[SuiteCheckout, ...]
    """
    The copies, each used for one break at a time.
    """

    recorded: SuiteResult
    """
    What each test ran at the head.
    """

    importer_distances: Mapping[PurePosixPath, Mapping[PurePosixPath, int]]
    """
    For each changed file, the files importing it and how indirectly.
    """

    touched_tests: frozenset[str]
    """
    The tests the change adds or edits, without their parameters.
    """

    deadline: float
    """
    The monotonic time after which no further break is tried.
    """

    seconds_per_break: float = 45.0
    """
    The recorded running time of the tests tried on one break at most.
    """

    first_position: int = 0
    """
    The place of the first break among all those tried in the same copies.
    """

    trusted_tests: set[str] = field(default_factory=set)
    """
    The tests seen to pass alone without any break.
    """

    # %% the tests for one break

    def tests_for(self, *, code_break: CodeBreak) -> TestsForBreak | None:
        """
        :return: The tests that can notice *code_break*, ``None`` when none runs it.
        """
        places = [
            CodeLine(path=code_break.path, number=number) for number in code_break.lines
        ]
        running = {
            test
            for place in places
            for test in self.recorded.tests_by_line.get(place, ())
            if self.recorded.endings[test].passed
        }
        distances: Mapping[PurePosixPath, int] = {}
        if not running:
            if self.recorded.loaded_lines.isdisjoint(places):
                return None
            distances = self.importer_distances.get(code_break.path, {})
            running = {
                test
                for test, ending in self.recorded.endings.items()
                if ending.passed and TestFiles.file_of(test=test) in distances
            }
            if not running:
                return None
        kept, is_every_test = self.within_time(tests=running, distances=distances)
        neighbours = self.neighbours_of(tests=running)
        added, _ = self.within_time(
            tests=neighbours, distances={}, spent=self.seconds_of(tests=kept)
        )
        return TestsForBreak(tests=(*kept, *added), is_every_test=is_every_test)

    def neighbours_of(self, *, tests: set[str]) -> set[str]:
        """
        :return: The other tests that may depend on what *tests* run without being seen
            to, as an earlier test filled a cache: those the change touches, and those
            of the same files.
        """
        files = {TestFiles.file_of(test=test) for test in tests}
        return {
            test
            for test, ending in self.recorded.endings.items()
            if ending.passed
            and test not in tests
            and (
                test.partition("[")[0] in self.touched_tests
                or TestFiles.file_of(test=test) in files
            )
        }

    def seconds_of(self, *, tests: Iterable[str]) -> float:
        """
        :return: How long *tests* took together at the head.
        """
        return sum(self.recorded.endings[test].seconds for test in tests)

    def within_time(
        self,
        *,
        tests: set[str],
        distances: Mapping[PurePosixPath, int],
        spent: float = 0.0,
    ) -> tuple[tuple[str, ...], bool]:
        """
        :param distances: How indirectly each test file imports the broken one.
        :param spent: The seconds other tests of the same break already take.
        :return: The likeliest of *tests* to notice that one break has time for, and
            whether they are all of them.
        """
        ordered = sorted(
            tests,
            key=lambda test: (
                test.partition("[")[0] not in self.touched_tests,
                distances.get(TestFiles.file_of(test=test), 0),
                self.recorded.endings[test].seconds,
            ),
        )
        kept, total = [], spent
        for test in ordered:
            total += self.recorded.endings[test].seconds
            if (kept or spent) and total > self.seconds_per_break:
                break
            kept.append(test)
        return tuple(kept), len(kept) == len(ordered)

    def groups_of(self, *, tests: tuple[str, ...]) -> Iterator[TestFiles]:
        """
        :return: The files of *tests*, by suite, the first test's suite first.
        """
        yield from TestFiles.grouped(
            paths=[TestFiles.file_of(test=test) for test in tests], size=60
        )

    # %% one break

    def result_of(
        self, *, chosen: ChosenBreak, position: int, idle: Queue[SuiteCheckout]
    ) -> BreakResult:
        """
        :param position: The break's place among all, which no other shares.
        :param idle: The copies not in use.
        :return: What the tests make of the break.
        """
        found = self.tests_for(code_break=chosen.code_break)
        if found is None:
            return chosen.result(verdict=BreakVerdict.NOT_RUN)
        checkout = idle.get()
        if time.monotonic() > self.deadline:
            idle.put(checkout)
            return chosen.result(verdict=BreakVerdict.UNTRIED, tests=len(found.tests))
        started = time.monotonic()
        noticed_by = self.first_noticing(
            checkout=checkout, chosen=chosen, tests=found.tests, position=position
        )
        idle.put(checkout)
        return chosen.result(
            verdict=chosen.verdict(
                is_noticed=bool(noticed_by), is_every_test=found.is_every_test
            ),
            noticed_by=noticed_by,
            tests=len(found.tests),
            seconds=time.monotonic() - started,
        )

    def first_noticing(
        self,
        *,
        checkout: SuiteCheckout,
        chosen: ChosenBreak,
        tests: tuple[str, ...],
        position: int,
    ) -> str:
        """
        :return: The first of *tests* that fails with the break and passes without it,
            empty when none does.
        """
        path = checkout.root / chosen.code_break.path
        text = chosen.code.head.text
        TextFile(path=path).write(text=chosen.code_break.broken_text(text=text))
        os.utime(path, (FIRST_BROKEN_TIME + position + 1,) * 2)
        failed = ""
        estimate = self.seconds_of(tests=tests)
        for group in self.groups_of(tests=tests):
            result = checkout.run_group(
                files=group,
                settings=ProbeSettings(
                    selected_tests=frozenset(tests), stops_at_failure=True
                ),
                timeout=3 * estimate + 20,
            )
            failing = [name for name, one in result.endings.items() if one.failed]
            if failing or result.timed_out:
                failed = failing[0] if failing else "the tests no longer end"
                break
        self.put_back(path=path, text=text)
        if not failed or failed not in self.recorded.endings:
            return failed
        if failed in self.trusted_tests or self.passes_alone(
            checkout=checkout, test=failed
        ):
            self.trusted_tests.add(failed)
            return failed
        remaining = tuple(test for test in tests if test != failed)
        return (
            self.first_noticing(
                checkout=checkout,
                chosen=chosen,
                tests=remaining,
                position=position,
            )
            if remaining
            else ""
        )

    @staticmethod
    def put_back(*, path: Path, text: str) -> None:
        """
        Write the head's *text* again, as a file newer than its compiled version.
        """
        TextFile(path=path).write(text=text)
        os.utime(path, (FIRST_BROKEN_TIME - 1,) * 2)

    @staticmethod
    def passes_alone(*, checkout: SuiteCheckout, test: str) -> bool:
        """
        :return: Whether *test* passes by itself in the unbroken *checkout*.
        """
        result = checkout.run_group(
            files=TestFiles(paths=(TestFiles.file_of(test=test),)),
            settings=ProbeSettings(selected_tests=frozenset({test})),
            timeout=120,
        )
        return test in result.endings and result.endings[test].passed

    # %% all of them

    def results(self, *, breaks: tuple[ChosenBreak, ...]) -> tuple[BreakResult, ...]:
        """
        :return: What the tests make of each of *breaks*, in their order.
        """
        idle: Queue[SuiteCheckout] = Queue()
        for checkout in self.checkouts:
            idle.put(checkout)
        with ThreadPoolExecutor(max_workers=len(self.checkouts)) as pool:
            return tuple(
                pool.map(
                    lambda numbered: self.result_of(
                        chosen=numbered[1], position=numbered[0], idle=idle
                    ),
                    enumerate(breaks, start=self.first_position),
                )
            )
