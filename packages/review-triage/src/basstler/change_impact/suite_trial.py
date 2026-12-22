"""
Trying a change on the workspace's tests, and recording what they run.
"""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from basstler.change_impact.change_trial import Trial
from basstler.change_impact.recorded_run import (
    ProbedSuiteRun,
    ProbeOutput,
    ProbeSettings,
    RunRecord,
)
from basstler.package_map import Workspace

# %% the tests chosen


@dataclass(frozen=True)
class TestSelection:
    """
    The tests a change is tried on.
    """

    __test__ = False

    known_tests: frozenset[str]
    """
    Every test the record holds; a test it does not hold always runs.
    """

    selected_tests: frozenset[str]
    """
    Those of :attr:`known_tests` that run.
    """

    suites: frozenset[PurePosixPath]
    """
    The directory of each suite started: one with a selected test or a changed file.
    """


# %% the trials


@dataclass(frozen=True)
class SuiteTrial(Trial):
    """
    A run of the workspace's tests, all of them or those selected.
    """

    selection: TestSelection | None = None
    """
    The tests that run, ``None`` for every one.
    """

    def results(self, copy: Path) -> Mapping[str, str]:
        with tempfile.TemporaryDirectory() as directory:
            return {
                test: outcome
                for output in self.outputs(copy, Path(directory), False).values()
                for test, outcome in output.ending.outcomes.items()
            }

    def record(self, copy: Path, commit: str) -> RunRecord:
        """
        :param commit: The commit *copy* holds.
        :return: Which functions each test runs there.
        """
        with tempfile.TemporaryDirectory() as directory:
            return RunRecord.from_outputs(
                commit, self.outputs(copy, Path(directory), True)
            )

    def outputs(
        self, copy: Path, directory: Path, records_runs: bool
    ) -> dict[PurePosixPath, ProbeOutput]:
        """
        Run the tests with *copy* as the working directory, as a suite expects.

        :param directory: Where the suites' processes write.
        :param records_runs: Whether they record what each test runs.
        :return: What each suite's processes wrote, by its directory.
        """
        selection = self.selection
        run = ProbedSuiteRun(
            Workspace(copy),
            probe_directory=directory,
            settings=ProbeSettings(
                str(copy),
                records_runs,
                *(
                    ()
                    if selection is None
                    else (selection.known_tests, selection.selected_tests)
                ),
            ),
        )
        with contextlib.chdir(copy):
            return run.outputs(
                suite
                for suite in run.suites
                if selection is None or run.suite_directory(suite) in selection.suites
            )
