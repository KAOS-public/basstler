"""
Running a change's own tests on both sides, and the document of what that shows.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.own_tests.change import FunctionSource, OwnTestChange
from basstler.own_tests.returned_values import FunctionValues, ReturnedValues
from basstler.own_tests.side import RunRecord, RunSettings, Side
from basstler.own_tests.verdict import Label, SideRuns, TestVerdict


@dataclass(frozen=True, kw_only=True)
class ComparisonResult:
    """
    What a change's own tests show.
    """

    title: str
    """
    What the change is called.
    """

    base: str
    """
    The commit before the change.
    """

    head: str
    """
    The commit after it.
    """

    tests: tuple[TestVerdict, ...]
    """
    What each new or changed test shows.
    """

    functions: tuple[FunctionSource, ...]
    """
    The changed functions of the code.
    """

    called: frozenset[tuple[str, str]]
    """
    The path and name of the changed functions the tests ran.
    """

    values: tuple[FunctionValues, ...]
    """
    What the calls of the changed functions gave back, when that was asked for.
    """

    install_seconds: float
    """
    How long the two environments took to install.
    """

    run_seconds: float
    """
    How long everything else took.
    """

    @cached_property
    def functions_not_called(self) -> tuple[FunctionSource, ...]:
        """
        The changed functions none of the tests ran.
        """
        return tuple(
            function
            for function in self.functions
            if (function.path.as_posix(), function.qualified_name) not in self.called
        )


@dataclass(frozen=True, kw_only=True)
class OwnTestComparison:
    """
    Runs the tests a change adds or edits on the code before and after it.
    """

    git: GitCommandRunner
    """
    The checkout holding both commits.
    """

    title: str
    """
    What the change is called.
    """

    base: str
    """
    The commit before the change.
    """

    head: str
    """
    The commit after it.
    """

    records_values: bool = False
    """
    Whether what the changed functions give back is compared too.
    """

    seconds_per_test: int = 60
    """
    After how many seconds one case is stopped.
    """

    seconds: float = 240
    """
    How long all runs together may take.
    """

    report: Callable[[str], None] = print
    """
    Told what happens now.
    """

    @cached_property
    def change(self) -> OwnTestChange:
        """
        The files the change touches.
        """
        return OwnTestChange(
            files=CommitRange(
                git=self.git,
                base_commit=GitCommit(object_hash=self.base),
                head_commit=GitCommit(object_hash=self.head),
            ).file_versions()
        )

    def result(self, *, directory: Path) -> ComparisonResult:
        """
        :param directory: An empty directory for the two copies.
        :return: What the tests show.
        """
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=2) as pool:
            before, after = pool.map(
                self.side_at,
                (self.base, self.head),
                (directory / "before", directory / "after"),
            )
            before.take_tests_of(commit=self.head)
            installing = time.monotonic()
            list(pool.map(Side.install, (before, after)))
        installed = time.monotonic()
        runs = self.runs(before=before, after=after, ends_at=installed + self.seconds)
        verdicts = self.verdicts(runs=runs, root=after.root)
        return ComparisonResult(
            title=self.title,
            base=self.base,
            head=self.head,
            tests=verdicts,
            functions=self.change.functions,
            called=frozenset().union(*(run.called for run in runs.after)),
            values=tuple(
                ReturnedValues(before=runs.before, after=runs.after).functions()
            )
            if self.records_values
            else (),
            install_seconds=round(installed - installing, 1),
            run_seconds=round(time.monotonic() - installed + installing - started, 1),
        )

    def side_at(self, commit: str, directory: Path) -> Side:
        """
        :return: A copy of *commit* in *directory*.
        """
        directory.mkdir(parents=True)
        return Side.cloned(
            source=self.git.working_directory, commit=commit, directory=directory
        )

    def runs(self, *, before: Side, after: Side, ends_at: float) -> SideRuns:
        """
        Run every test twice on each side, and twice more where a difference shows.
        """
        settings = RunSettings(
            tests=tuple(test.test_identifier for test in self.change.tests),
            watched_files=tuple(
                dict.fromkeys(function.path for function in self.change.functions)
            ),
            recorded_functions=tuple(
                (function.path.as_posix(), function.qualified_name)
                for function in self.change.functions
            )
            if self.records_values
            else (),
            added_files=frozenset(path.name for path in self.change.added_files),
            seconds_per_test=self.seconds_per_test,
        )
        runs = SideRuns(before=(), after=())
        for seeds in ((0, 1), (2, 3)):
            self.report(f"{len(settings.tests)} tests on both sides")
            runs = self.with_runs(
                runs=runs,
                sides=(before, after),
                settings=settings,
                ends_at=ends_at,
                seeds=seeds,
            )
            differing = tuple(
                verdict.test.test_identifier
                for verdict in self.verdicts(runs=runs, root=after.root)
                if verdict.verdict.label in (Label.DIFFERENT, Label.RAISED_BEFORE)
            )
            if not differing:
                break
            settings = replace(settings, tests=differing)
        return runs

    @staticmethod
    def with_runs(
        *,
        runs: SideRuns,
        sides: tuple[Side, Side],
        settings: RunSettings,
        ends_at: float,
        seeds: tuple[int, ...],
    ) -> SideRuns:
        """
        :return: *runs* with one more run on each side for each seed.
        """

        def run(side: Side) -> tuple[RunRecord, ...]:
            """
            :return: The runs on one side, one after the other.
            """
            return tuple(
                side.run(settings=settings, ends_at=ends_at, seed=seed)
                for seed in seeds
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            before, after = pool.map(run, sides)
        return SideRuns(before=runs.before + before, after=runs.after + after)

    def verdicts(self, *, runs: SideRuns, root: Path) -> tuple[TestVerdict, ...]:
        """
        :param root: The copy after the change.
        :return: What each test shows by *runs*.
        """
        return tuple(
            runs.verdicts(
                tests=self.change.tests,
                root=root,
                added_files=self.change.added_files,
            )
        )
