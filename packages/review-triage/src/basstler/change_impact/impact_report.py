"""
What a change can affect, as far as a record of what each test runs shows, and the words
it is reported in.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.affected_tests import SuiteRun, SuiteSelection
from basstler.change_impact.code_changes import (
    ChangedFile,
    CodeChange,
    CodeChangeKind,
)
from basstler.change_impact.recorded_run import RunRecord, SuiteRunRecord
from basstler.change_impact.suite_trial import TestSelection
from basstler.git.commit_range import FileVersions
from basstler.package_map import Workspace
from basstler.locations import WorkspaceLocation

# %% the answer


@dataclass(frozen=True)
class ChangeImpact:
    """
    What the record says about each change of a range of commits.
    """

    record: RunRecord
    """
    What each test ran, best at the change's base.
    """

    files: tuple[FileVersions, ...]
    """
    Each file changed.
    """

    workspace: Workspace
    """
    The workspace whose suites declare which files they read.
    """

    @cached_property
    def changes(self) -> tuple[CodeChange, ...]:
        """
        Each change of what a file does.
        """
        return tuple(
            change for file in self.files for change in ChangedFile(file).changes()
        )

    def of_kind(self, *kinds: CodeChangeKind) -> tuple[CodeChange, ...]:
        """
        :return: The changes that are one of *kinds*.
        """
        return tuple(change for change in self.changes if change.kind in kinds)

    @cached_property
    def changed_functions(self) -> tuple[CodeChange, ...]:
        """
        The functions of the packages' sources whose inside or signature changed.
        """
        return tuple(
            change
            for change in self.of_kind(CodeChangeKind.BODY, CodeChangeKind.SIGNATURE)
            if self.is_source(change.path)
        )

    @cached_property
    def unanswered(self) -> tuple[CodeChange, ...]:
        """
        The changes that can break a test that never runs the function changed.
        """
        return self.of_kind(
            CodeChangeKind.REMOVED,
            CodeChangeKind.SIGNATURE,
            CodeChangeKind.CLASS,
            CodeChangeKind.METHODS,
            CodeChangeKind.MODULE,
            CodeChangeKind.FILE,
        )

    @staticmethod
    def is_source(path: PurePosixPath) -> bool:
        """
        :return: Whether *path* is in a package's sources rather than its tests.
        """
        source = WorkspaceLocation.PACKAGE_SOURCE.parts
        return path.parts[2 : 2 + len(source)] == source

    def tests_running(self, change: CodeChange) -> frozenset[str]:
        """
        :return: The recorded tests that ran the function *change* names.
        """
        return self.record.tests_by_function.get(change.recorded_name, frozenset())

    def packages_of(self, tests: Iterable[str]) -> Counter[str]:
        """
        :return: How many of *tests* each suite holds, by the suite's package.
        """
        return Counter(self.package_of(PurePosixPath(test)) for test in tests)

    @staticmethod
    def package_of(path: PurePosixPath) -> str:
        """
        :return: The name of the package, or of the shared helpers, *path* is in.
        """
        first, *others = path.parts
        return others[0] if first == WorkspaceLocation.PACKAGES.name else first

    # %% the tests to run

    def suites_depending_on(self, change: CodeChange) -> set[PurePosixPath]:
        """
        :return: The directory of each suite *change* can break without a test running
            it: those whose environment installs a Python file's package, and those
            basstler's own choice names for any other file.
        """
        suite_run = SuiteRun(self.workspace)
        choice = SuiteSelection(suite_run, (change.path,))
        if choice.changes_every_suite(change.path):
            return {suite.directory for suite in self.record.suites}
        importing = choice.affected.of_changed_file(change.path)
        return {
            suite_run.suite_directory(suite)
            for suite in suite_run.suites
            if (
                choice.reads_by_record(suite, change.path) is not None
                if change.kind is CodeChangeKind.FILE
                else suite.distribution in importing
            )
        }

    @cached_property
    def selection(self) -> TestSelection:
        """
        The tests that can end differently: those that ran a changed body, read a
        changed file or left an incomplete record, and every test of each suite a change
        the record cannot answer for can break.
        """
        whole_suites = {
            suite
            for change in self.unanswered
            for suite in self.suites_depending_on(change)
        }
        selected = set(self.record.readers_of(file.path for file in self.files)).union(
            *(
                self.tests_running(change)
                for change in self.of_kind(CodeChangeKind.BODY)
            ),
            *(
                suite.tests
                for suite in self.record.suites
                if suite.directory in whole_suites
            ),
        )
        if self.changes:
            selected |= self.record.incomplete_tests
        return TestSelection(
            frozenset(self.record.outcomes),
            frozenset(selected),
            frozenset(
                suite.directory
                for suite in self.record.suites
                if suite.directory in whole_suites
                or not selected.isdisjoint(suite.tests)
                or any(file.path.is_relative_to(suite.directory) for file in self.files)
            ),
        )

    @cached_property
    def running_selection(self) -> TestSelection:
        """
        The tests that ran a function whose inside or signature changed, a quick first
        look that proves nothing about the tests left out.
        """
        return TestSelection(
            frozenset(self.record.outcomes),
            self.touched_tests,
            frozenset(
                suite.directory
                for suite in self.record.suites
                if not self.touched_tests.isdisjoint(suite.tests)
            ),
        )

    @cached_property
    def touched_tests(self) -> frozenset[str]:
        """
        The tests that ran a changed function.
        """
        return frozenset().union(
            *(self.tests_running(change) for change in self.changed_functions)
        )

    @cached_property
    def untouched_suites(self) -> tuple[SuiteRunRecord, ...]:
        """
        The suites that ran and none of whose tests ran a changed function.
        """
        return tuple(
            suite
            for suite in self.record.suites
            if suite.ran and self.touched_tests.isdisjoint(suite.tests)
        )


# %% its words


@dataclass(frozen=True)
class ImpactReport:
    """
    What a change can affect, short enough to read in a minute.
    """

    impact: ChangeImpact
    """
    What is reported.
    """

    longest_list: int = 12
    """
    How many entries of one list are printed before the rest are only counted.
    """

    def shortened(self, lines: list[str]) -> list[str]:
        """
        :return: *lines*, those beyond :attr:`longest_list` only counted.
        """
        left_out = len(lines) - self.longest_list
        if left_out <= 0:
            return lines
        return [*lines[: self.longest_list], f"  ... and {left_out} more"]

    @staticmethod
    def label(change: CodeChange) -> str:
        """
        :return: What *change* names, and its file's name.
        """
        if not change.name:
            return change.path.name
        return f"{change.name} ({change.path.name})"

    def text(self) -> str:
        """
        :return: The report.
        """
        return "\n".join(
            (
                *self.summary(),
                *self.functions_no_test_runs(),
                *self.functions_run(),
                *self.unanswered(),
                *self.untouched(),
                *self.unknown(),
            )
        )

    def summary(self) -> list[str]:
        """
        :return: What changed and what the record holds.
        """
        impact = self.impact
        new_count = len(impact.of_kind(CodeChangeKind.NEW))
        return [
            f"{len(impact.files)} files changed; {len(impact.changed_functions)} "
            f"source functions changed, {new_count} functions or classes are new.",
            f"Record: {len(impact.record.outcomes)} tests at "
            f"{impact.record.commit[:8]}.",
        ]

    def functions_no_test_runs(self) -> list[str]:
        """
        :return: The changed functions no recorded test ran.
        """
        names = [
            f"  {self.label(change)}"
            for change in self.impact.changed_functions
            if not self.impact.tests_running(change)
        ]
        if not names:
            return []
        return [
            "",
            f"No recorded test runs these {len(names)} (they can still break "
            "something):",
            *self.shortened(names),
        ]

    def functions_run(self) -> list[str]:
        """
        :return: The changed functions recorded tests ran, how many and in which
            packages, the most run first.
        """
        runs = sorted(
            (
                (len(tests), self.label(change), self.impact.packages_of(tests))
                for change in self.impact.changed_functions
                if (tests := self.impact.tests_running(change))
            ),
            key=lambda run: (-run[0], run[1]),
        )
        if not runs:
            return []
        lines = [
            f"  {count:5} {label}: "
            + ", ".join(
                f"{package} {tests}" for package, tests in packages.most_common()
            )
            for count, label, packages in runs
        ]
        return ["", "Tests that run each changed function:", *self.shortened(lines)]

    def unanswered(self) -> list[str]:
        """
        :return: The changes the record cannot answer for.
        """
        changes = self.impact.unanswered
        if not changes:
            return []
        labels: dict[CodeChangeKind, list[str]] = {kind: [] for kind in CodeChangeKind}
        for change in sorted(
            changes, key=lambda change: not self.impact.is_source(change.path)
        ):
            labels[change.kind].append(self.label(change))
        lines = [
            f"  {kind.value}: {', '.join(map(str.strip, self.shortened(names)))}"
            for kind, names in labels.items()
            if names
        ]
        return [
            "",
            f"The record cannot answer for these {len(changes)}: they can break a test "
            "that never runs them. Try the change to find out:",
            *lines,
        ]

    def untouched(self) -> list[str]:
        """
        :return: The packages none of whose tests ran a changed function.
        """
        names = sorted(
            {
                self.impact.package_of(suite.directory)
                for suite in self.impact.untouched_suites
            }
        )
        return [
            "",
            "Packages none of whose recorded tests run a changed function, which the "
            f"changes above can still break: {', '.join(names) or 'none'}.",
        ]

    def unknown(self) -> list[str]:
        """
        :return: What the record misses, and how many tests a trial runs.
        """
        record = self.impact.record
        missing = [
            self.impact.package_of(suite.directory)
            for suite in record.suites
            if not suite.ran
        ]
        selection = self.impact.selection
        return [
            "",
            "Unknown:",
            f"  {len(record.incomplete_tests)} of the "
            f"{len(record.tests_starting_programs)} tests that start another program "
            "have an incomplete record; any may run a changed function.",
            *(
                [f"  Suites that could not run: {', '.join(missing)}."]
                if missing
                else []
            ),
            "  What no test checks, and results a test takes from a cache an earlier "
            "test filled.",
            "",
            f"A trial runs {len(selection.selected_tests)} of "
            f"{len(selection.known_tests)} tests, and every test the record lacks; a "
            f"quick one the {len(self.impact.touched_tests)} that run a changed "
            "function.",
        ]
