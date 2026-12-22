"""
Session-start steps the tests of the session start build playbooks from: steps that
answer and record that they ran, raise, print or write output, or wait before answering.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Barrier, Event

from basstler.class_property import classproperty
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.text_file import TextFile

# %% steps that answer


@dataclass(frozen=True)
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

    def run(self, project_root: Path) -> StepReport:
        self.runs.append(self.summary_label)
        return StepReport(self.line)


@dataclass(frozen=True)
class Check(LocalStep):
    """
    A step reading what it reports.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "check"


@dataclass(frozen=True)
class ListingCheck(Check):
    """
    A check that lists what its line is about.
    """

    details: tuple[str, ...] = ()
    """
    What it lists, in order.
    """

    def run(self, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, listing :attr:`details` too.
        """
        return StepReport(super().run(project_root).line, self.details)


@dataclass(frozen=True)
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

    def run(self, project_root: Path) -> StepReport:
        """
        :meth:`LocalStep.run`, after writing :attr:`written_file`.
        """
        time.sleep(self.seconds)
        TextFile(project_root / self.written_file).write(self.line)
        return super().run(project_root)


# %% steps that misbehave


@dataclass(frozen=True)
class RaisingStep(LocalStep):
    """
    A local step that raises instead of answering.
    """

    error: Exception = field(default_factory=RuntimeError, compare=False)
    """
    What it raises.
    """

    def run(self, project_root: Path) -> StepReport:
        raise self.error


@dataclass(frozen=True)
class PrintingStep(LocalStep):
    """
    A local step that prints its line before answering it.
    """

    def run(self, project_root: Path) -> StepReport:
        print(self.line)
        return super().run(project_root)


@dataclass(frozen=True)
class OutputWritingStep(LocalStep):
    """
    A local step that writes its line to standard output's descriptor, itself and
    through a child process, before answering it.
    """

    def run(self, project_root: Path) -> StepReport:
        os.write(sys.__stdout__.fileno(), f"{self.line}\n".encode())
        subprocess.run((sys.executable, "-c", f"print({self.line!r})"), check=True)
        return super().run(project_root)


@dataclass(frozen=True)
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
        return "waiting step"

    def run(self, project_root: Path) -> StepReport:
        self.waited_for.wait()
        return super().run(project_root)


@dataclass(frozen=True)
class WaitingCheck(WaitingStep, Check):
    """
    A check answering only once what it waits for lets it.
    """

    @classproperty
    def summary_label(cls) -> str:
        return "waiting check"
