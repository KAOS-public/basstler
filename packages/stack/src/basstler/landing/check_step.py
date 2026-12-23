"""
The steps a batch is checked with, and how each of them ended.
"""

from __future__ import annotations

import shlex
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from basstler.affected_tests import (
    PytestSuite,
    SuiteRun,
    SuiteRunExitCode,
    SuiteSelection,
)
from basstler.exit_codes import ExitCode
from basstler.git.commit import GitCommit
from basstler.json_model import ValidatedJSONModel
from basstler.package_map import Workspace
from basstler.program_call import ProgramCall

# %% how a step ended


class StepResult(ValidatedJSONModel):
    """
    How one step ended.
    """

    step: str
    """
    The step's name.
    """

    exit_status: int
    """
    The status it exited with.
    """

    seconds: float
    """
    How long it ran on this machine.
    """

    @property
    def passed(self) -> bool:
        """
        Whether it exited with a success.
        """
        return self.exit_status == 0


# %% the steps


@dataclass(frozen=True, kw_only=True)
class CheckStep(ABC):
    """
    One thing that has to pass on a checkout.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """
        What the step is reported as.
        """

    @abstractmethod
    def applies_in(self, *, checkout: Path) -> bool:
        """
        :return: Whether *checkout* has what the step checks.
        """

    @abstractmethod
    def exit_status_in(self, *, checkout: Path) -> int:
        """
        Run the step, showing its output.

        :return: The status it exited with.
        """

    def run(self, *, checkout: Path) -> StepResult:
        """
        :return: How the step ended on *checkout*.
        """
        started = time.monotonic()
        exit_status = self.exit_status_in(checkout=checkout)
        return StepResult(
            step=self.name,
            exit_status=exit_status,
            seconds=round(time.monotonic() - started, 1),
        )


@dataclass(frozen=True, kw_only=True)
class CommandStep(CheckStep):
    """
    A command run in the checkout's root.
    """

    call: ProgramCall
    """
    The command.
    """

    @property
    def name(self) -> str:
        return shlex.join(self.call.words)

    def applies_in(self, *, checkout: Path) -> bool:
        return True

    def exit_status_in(self, *, checkout: Path) -> int:
        return subprocess.run(self.call.words, cwd=checkout).returncode


@dataclass(frozen=True, kw_only=True)
class SuiteStep(CheckStep):
    """
    One test suite of a basstler workspace, run in an environment of its own.
    """

    suite_directory: PurePosixPath
    """
    The directory of the suite's tests, relative to the workspace's root.
    """

    pytest_arguments: tuple[str, ...]
    """
    What pytest is called with after the suite's directory.
    """

    @property
    def name(self) -> str:
        return str(self.suite_directory)

    def suite_run_in(self, *, checkout: Path) -> SuiteRun:
        """
        :return: The run of *checkout*'s suites.
        """
        return SuiteRun(
            workspace=Workspace(root=checkout), pytest_arguments=self.pytest_arguments
        )

    def suite_in(self, *, checkout: Path) -> PytestSuite | None:
        """
        :return: The suite as *checkout* has it; none when it has no such suite.
        """
        run = self.suite_run_in(checkout=checkout)
        return next(
            (
                suite
                for suite in run.suites
                if run.suite_directory(suite=suite) == self.suite_directory
            ),
            None,
        )

    def applies_in(self, *, checkout: Path) -> bool:
        return self.suite_in(checkout=checkout) is not None

    def exit_status_in(self, *, checkout: Path) -> ExitCode:
        passes = self.suite_run_in(checkout=checkout).passes(
            suite=self.suite_in(checkout=checkout)
        )
        return SuiteRunExitCode.SUCCESS if passes else SuiteRunExitCode.SUITES_FAILED


# %% which steps a batch needs


class StepChoice(ABC):
    """
    What decides the steps a batch is checked with.
    """

    @abstractmethod
    def steps_for(self, *, checkout: Path, base: GitCommit) -> tuple[CheckStep, ...]:
        """
        :param checkout: The merged batch, checked out.
        :param base: The commit it was merged onto.
        :return: Every step that has to pass before it lands.
        """


@dataclass(frozen=True, kw_only=True)
class GivenCommands(StepChoice):
    """
    The same commands for every batch.
    """

    calls: tuple[ProgramCall, ...]
    """
    The commands.
    """

    def steps_for(self, *, checkout: Path, base: GitCommit) -> tuple[CheckStep, ...]:
        return tuple(CommandStep(call=call) for call in self.calls)


@dataclass(frozen=True, kw_only=True)
class AffectedSuites(StepChoice):
    """
    The test suites of a basstler workspace the whole batch can make pass or fail.
    """

    pytest_arguments: tuple[str, ...] = ()
    """
    What every suite's pytest is called with after the suite's directory.
    """

    def steps_for(self, *, checkout: Path, base: GitCommit) -> tuple[CheckStep, ...]:
        run = SuiteRun(workspace=Workspace(root=checkout))
        selection = SuiteSelection(
            run=run,
            changed_files=SuiteSelection.changed_files_since(
                revision=base.object_hash, root=checkout
            ),
        )
        return tuple(
            SuiteStep(
                suite_directory=run.suite_directory(suite=suite),
                pytest_arguments=self.pytest_arguments,
            )
            for suite in selection.chosen_suites
        )
