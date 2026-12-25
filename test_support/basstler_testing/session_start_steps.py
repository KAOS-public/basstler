"""
Session-start steps the tests of the session start build playbooks from: steps that
answer and record that they ran, raise, print or write output, or wait before answering.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Barrier, Event

from basstler.class_property import classproperty
from basstler.locations import ProjectLocation
from basstler.playbook.session_start import (
    ChangingStep,
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import SessionStartStepVariable

# %% steps that answer


@dataclass(frozen=True, kw_only=True)
class LocalStep(SessionStartStep):
    """
    A step writing the clone's own files, answering its line and recording its label.
    """

    line: str
    """
    What its row says.
    """

    runs: list[str] = field(default_factory=list, compare=False)
    """
    The labels of the steps run so far, in order, shared by the steps of one test.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.WRITE_LOCAL_FILES

    @classproperty
    def summary_label(cls) -> str:
        return "local files"

    def run(self, *, project_root: Path) -> StepReport:
        self.runs.append(self.summary_label)
        return StepReport(line=self.line)


@dataclass(frozen=True, kw_only=True)
class Check(LocalStep):
    """
    A step reading what it reports.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        """
        :attr:`SessionStartStep.phase`: a check.
        """
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        """
        :attr:`SessionStartStep.summary_label` of a check.
        """
        return "check"


@dataclass(frozen=True, kw_only=True)
class ListingCheck(Check):
    """
    A check that lists what its line is about.
    """

    details: tuple[str, ...] = ()
    """
    What it lists, in order.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, listing :attr:`details` too.
        """
        return StepReport(
            line=super().run(project_root=project_root).line, details=self.details
        )


@dataclass(frozen=True, kw_only=True)
class FileCheck(Check):
    """
    A check saying whether the file :attr:`SessionStartStepVariable.CHECKED_FILE` names
    is there.
    """

    line: str = "is there"
    """
    What its row says where the file is there.
    """

    line_without_file: str = "is not there"
    """
    What its row says where it is not.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, saying :attr:`line_without_file` where there is no file.
        """
        report = super().run(project_root=project_root)
        if Path(os.environ[SessionStartStepVariable.CHECKED_FILE]).exists():
            return report
        return StepReport(line=self.line_without_file)


@dataclass(frozen=True, kw_only=True)
class SilentStep(LocalStep):
    """
    A step with nothing to say.
    """

    def run(self, *, project_root: Path) -> None:
        """
        :meth:`LocalStep.run`, answering nothing.
        """
        super().run(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class InstructingStep(LocalStep):
    """
    A step with a section of the local instructions, and a row only where it has a line.
    """

    line: str | None = None
    """
    :attr:`LocalStep.line`, ``None`` for no row.
    """

    section: str
    """
    The section's text.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        """
        :attr:`SessionStartStep.phase`: a section of the local instructions.
        """
        return SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, answering :attr:`section` too.
        """
        return StepReport(line=self.line, local_instructions=self.section)


@dataclass(frozen=True, kw_only=True)
class LocalInstructionsReadingUpdate(LocalStep):
    """
    A step bringing something up to date that reports the local instructions it finds.
    """

    line: str = "never said"
    """
    :attr:`LocalStep.line`, which it does not report.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        """
        :attr:`SessionStartStep.phase`: an update.
        """
        return SessionStartPhase.UPDATE

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, reporting the file's lines.
        """
        return StepReport.from_text(
            text=TextFile(path=project_root / ProjectLocation.LOCAL_INSTRUCTIONS).read()
        )


@dataclass(frozen=True, kw_only=True)
class SlowUpdate(LocalStep):
    """
    A step bringing something up to date that is still at it long after a check started
    beside it has read what it writes.
    """

    written_file: str = "slow-update.txt"
    """
    The file it writes at the end, relative to the project's root.
    """

    seconds: float = 2.0
    """
    How long it takes.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        """
        :attr:`LocalStep.phase`, of a step that updates something.
        """
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        """
        :attr:`LocalStep.summary_label`, naming this step.
        """
        return "slow update"

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, after writing :attr:`written_file`.
        """
        time.sleep(self.seconds)
        TextFile(path=project_root / self.written_file).write(text=self.line)
        return super().run(project_root=project_root)


# %% a step that changes the checkout


@dataclass(frozen=True, kw_only=True)
class CheckoutChange(ChangingStep):
    """
    A step whose change of the checkout, and the preparation before it, each take as
    long as they are given.
    """

    line: str
    """
    What its row says, and what it writes.
    """

    preparing_seconds: float = 0.0
    """
    How long the preparation takes.
    """

    changing_seconds: float = 0.0
    """
    How long the change takes, after which it writes :attr:`changed_file`.
    """

    prepared: Event = field(default_factory=Event, compare=False)
    """
    Set once the preparation is over.
    """

    begun_file: str = "begun.txt"
    """
    The file it writes when the change begins, relative to the project's root.
    """

    changed_file: str = "changed.txt"
    """
    The file it writes, relative to the project's root.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "checkout"

    def prepare(self, *, project_root: Path) -> Callable[[], StepReport]:
        time.sleep(self.preparing_seconds)
        self.prepared.set()
        return lambda: self.change(project_root=project_root)

    def change(self, *, project_root: Path) -> StepReport:
        """
        :param project_root: The checkout to write to.
        :return: The step's row, once the file is written.
        """
        TextFile(path=project_root / self.begun_file).write(text="")
        time.sleep(self.changing_seconds)
        TextFile(path=project_root / self.changed_file).write(text=self.line)
        return StepReport(line=self.line)


# %% steps that misbehave


@dataclass(frozen=True, kw_only=True)
class RaisingStep(LocalStep):
    """
    A local step that raises instead of answering.
    """

    error: Exception = field(default_factory=RuntimeError, compare=False)
    """
    What it raises.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, raising :attr:`error` instead.
        """
        raise self.error


@dataclass(frozen=True, kw_only=True)
class PrintingStep(LocalStep):
    """
    A local step that prints its line before answering it.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, printing the line first.
        """
        print(self.line)
        return super().run(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class OutputWritingStep(LocalStep):
    """
    A local step that writes its line to standard output's descriptor, itself and
    through a child process, before answering it.
    """

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, writing the line to standard output first.
        """
        os.write(sys.__stdout__.fileno(), f"{self.line}\n".encode())
        subprocess.run((sys.executable, "-c", f"print({self.line!r})"), check=True)
        return super().run(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class WaitingStep(LocalStep):
    """
    A local step answering only once what it waits for lets it.
    """

    waited_for: Barrier | Event = field(default_factory=Event, compare=False)
    """
    A barrier the steps that meet share, or an event set to release the step.
    """

    @classproperty
    def summary_label(cls) -> str:
        """
        :attr:`SessionStartStep.summary_label` of a waiting step.
        """
        return "waiting step"

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, once :attr:`waited_for` lets it.
        """
        self.waited_for.wait()
        return super().run(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class RepeatableWaitingStep(WaitingStep):
    """
    A waiting step a command does by hand.
    """

    @classproperty
    def retry_command(cls) -> str:
        """
        :attr:`SessionStartStep.retry_command`, of this step.
        """
        return "do-by-hand"


@dataclass(frozen=True, kw_only=True)
class WaitingCheck(WaitingStep, Check):
    """
    A check answering only once what it waits for lets it.
    """

    @classproperty
    def summary_label(cls) -> str:
        """
        :attr:`SessionStartStep.summary_label` of a waiting check.
        """
        return "waiting check"


@dataclass(frozen=True, kw_only=True)
class SlowCheck(Check):
    """
    A check whose answer is waited for past the deadline.
    """

    seconds: float
    """
    How long it takes.
    """

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        :attr:`SessionStartStep.outlasts_deadline`, of this check.
        """
        return True

    def run(self, *, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, after :attr:`seconds`.
        """
        time.sleep(self.seconds)
        return super().run(project_root=project_root)
