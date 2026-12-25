"""
What runs when a session starts: the playbook's session-start steps, each answering a row
of the session start's summary, a section of the project's local instructions, or both.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.playbook.session_start
"""

from __future__ import annotations

import importlib
import os
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import Executor, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import timedelta
from enum import IntEnum
from pathlib import Path
from time import monotonic
from typing import NoReturn

from cyclopts import App

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import StackExitCode
from basstler.interruption import InterruptibleThreads
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.exceptions import ReportLineNotPrintable
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.text_file import TextFile

SUMMARY_LABEL_WIDTH = 16
"""
The characters a summary row's label and colon fill, so every row's line starts in one
column.
"""

ROW_INDENTATION = "  "
"""
What a printed row opens with, before its label.
"""

DETAIL_INDENTATION = "    "
"""
What each line printed below a row opens with.
"""

NOT_CHECKED_PREFIX = "not checked - "
"""
What a row opens with when its step gave no answer, before the reason.
"""

# %% the steps


class SessionStartPhase(IntEnum):
    """
    When in a session start a step runs, in the order the phases run.
    """

    READY_THE_NOTES = 1
    """
    A step making the personal notes readable.
    """

    WRITE_LOCAL_FILES = 2
    """
    A step writing the clone's own files from the notes.
    """

    WRITE_LOCAL_INSTRUCTIONS = 3
    """
    A step with a section of :attr:`ProjectLocation.LOCAL_INSTRUCTIONS`, which it only
    reads. As that file is written whole, it runs again in a run that continues an
    earlier one.
    """

    RECORD_MERGED_ITEMS = 4
    """
    A step recording in the notes what merged since the last session.
    """

    UPDATE = 5
    """
    A step bringing what the session relies on up to date, in the clone or outside it; one
    that changes files of the checkout is a :class:`ChangingStep`.
    """

    CHECK = 6
    """
    A step reading what it reports, run at the same time as the other checks.
    """


@dataclass(frozen=True, kw_only=True)
class StepReport:
    """
    What one step answers: its row of the summary and its section of the project's local
    instructions.
    """

    line: str | None
    """
    The row's text after its label, ``None`` for a step without a row.
    """

    details: tuple[str, ...] = ()
    """
    What the line is about, each listed on a line of its own below the row.
    """

    local_instructions: str | None = None
    """
    The step's section of :attr:`ProjectLocation.LOCAL_INSTRUCTIONS`, ending in a line
    break, ``None`` for a step without one. Written only for a step of
    :attr:`SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS`.
    """

    @classmethod
    def from_text(cls, *, text: str) -> StepReport:
        """
        :param text: What the step says, of at least one line; it may quote what a
            service answered.
        :return: The report of its first line, listing the lines after it, without the
            characters that do not print.
        """
        line, *details = (cls.printable(text=line) for line in text.splitlines())
        return cls(line=line, details=tuple(details))

    @staticmethod
    def printable(*, text: str) -> str:
        """
        :param text: Any text.
        :return: It with a space for each whitespace character, and without the other
            characters that do not print.
        """
        return "".join(
            " " if character.isspace() else character
            for character in text
            if character.isspace() or character.isprintable()
        )

    def __post_init__(self) -> None:
        """
        :raises ReportLineNotPrintable: If a line would break the summary's layout.
        """
        for line in (self.line or "", *self.details):
            if not line.isprintable():
                raise ReportLineNotPrintable(line=line)


@dataclass(frozen=True, kw_only=True)
class Deadline:
    """
    The moment a session start stops waiting for its steps.
    """

    end: float
    """
    The moment, on the clock of :func:`time.monotonic`.
    """

    @classmethod
    def after(cls, *, seconds: float) -> Deadline:
        """
        :param seconds: How long from now.
        :return: The deadline that long from now.
        """
        return cls(end=monotonic() + seconds)

    @property
    def has_passed(self) -> bool:
        """
        Whether nothing is waited for any more.
        """
        return monotonic() >= self.end

    def wait_for(self, *answers: Future) -> None:
        """
        :param answers: What to wait for until all are done or the deadline passes.
        """
        wait(answers, timeout=max(0.0, self.end - monotonic()))


@dataclass(frozen=True, kw_only=True)
class SessionStartStep(PlaybookComponent, ABC):
    """
    One thing a playbook does when a session starts, reported in its summary.
    """

    @classproperty
    @abstractmethod
    def phase(cls) -> SessionStartPhase:
        """
        When in the session start the step runs.
        """

    @classproperty
    @abstractmethod
    def summary_label(cls) -> str:
        """
        The name of the step's row in the summary; of a step without a row, the one its
        failure is reported under.
        """

    @classproperty
    def retry_command(cls) -> str | None:
        """
        The command that does by hand what the step does, named where the step fails,
        ``None`` for a step without one.
        """
        return None

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        Whether a check runs, and is waited for, however long the session start takes.
        """
        return False

    @abstractmethod
    def run(self, *, project_root: Path) -> StepReport | None:
        """
        :param project_root: The checkout the session works in.
        :return: The step's report, ``None`` where it has nothing to say, which leaves
            its row out of the summary.
        """

    def answer_by(
        self, *, deadline: Deadline, executor: Executor, project_root: Path
    ) -> Future[StepReport | None]:
        """
        Run the step, waiting for it until the deadline.

        :param deadline: When to stop waiting.
        :param executor: What the step runs on.
        :param project_root: The checkout the session works in.
        :return: The step's report, not done where the deadline passed first.
        """
        answer = executor.submit(self.run, project_root=project_root)
        deadline.wait_for(answer)
        return answer


@dataclass(frozen=True, kw_only=True)
class ChangingStep(SessionStartStep, ABC):
    """
    A step whose change must never be left halfway: the change begins only before the
    deadline, and is then waited for however long it takes.
    """

    @abstractmethod
    def prepare(self, *, project_root: Path) -> Callable[[], StepReport | None]:
        """
        Do everything that comes before the change, changing nothing.

        :param project_root: The checkout the session works in.
        :return: The change, which begins when called and answers the step's row.
        """

    def run(self, *, project_root: Path) -> StepReport | None:
        return self.prepare(project_root=project_root)()

    def answer_by(
        self, *, deadline: Deadline, executor: Executor, project_root: Path
    ) -> Future[StepReport | None]:
        """
        :meth:`SessionStartStep.answer_by`, where only the preparation is left behind at
        the deadline.
        """
        preparation = executor.submit(self.prepare, project_root=project_root)
        deadline.wait_for(preparation)
        if not preparation.done() or deadline.has_passed:
            return Future()
        if preparation.exception() is not None:
            return preparation
        # Leaving the outer block waits for the change, also when Ctrl-C interrupts it.
        with (
            ThreadPoolExecutor(max_workers=1) as change_executor,
            InterruptibleThreads(),
        ):
            change = change_executor.submit(preparation.result())
            wait((change,))
        return change


# %% the summary


@dataclass(frozen=True, kw_only=True)
class SummaryRow:
    """
    One labelled row of the session start's summary.
    """

    summary_label: str
    """
    What the row reports on.
    """

    line: str
    """
    What the row says.
    """

    details: tuple[str, ...] = ()
    """
    The lines listed below the row.
    """

    @classmethod
    def from_failure(
        cls,
        *,
        summary_label: str,
        error: BaseException,
        retry_command: str | None = None,
    ) -> SummaryRow:
        """
        :param summary_label: The label of the step that raised.
        :param error: What it raised.
        :param retry_command: The command that does by hand what the step does.
        :return: The row saying the step's subject was not checked, and why, without any
            credential the error names, and the command where there is one.
        """
        return cls.not_checked(
            summary_label=summary_label,
            reason=cls.reason_of(error=error),
            retry_command=retry_command,
        )

    @staticmethod
    def reason_of(*, error: BaseException) -> str:
        """
        :param error: What was raised.
        :return: What it says, on one line and without any credential it names.
        """
        message = CredentialRedaction.from_environment().redacted(text=str(error))
        return (
            " ".join(StepReport.printable(text=message).split()) or type(error).__name__
        )

    @classmethod
    def from_lateness(
        cls,
        *,
        summary_label: str,
        deadline_seconds: float,
        retry_command: str | None = None,
    ) -> SummaryRow:
        """
        :param summary_label: The label of the step that did not answer in time.
        :param deadline_seconds: How long the run was waited for.
        :param retry_command: The command that does by hand what the step does.
        :return: The row saying the step's subject was not checked in time, and the
            command where there is one.
        """
        return cls.not_checked(
            summary_label=summary_label,
            reason=f"no answer within {deadline_seconds:g} s",
            retry_command=retry_command,
        )

    @classmethod
    def not_checked(
        cls, *, summary_label: str, reason: str, retry_command: str | None
    ) -> SummaryRow:
        """
        :param summary_label: The label of the step that gave no answer.
        :param reason: Why it gave none.
        :param retry_command: The command that does by hand what the step does.
        :return: The row saying so.
        """
        by_hand = f" - run: {retry_command}" if retry_command else ""
        return cls(
            summary_label=summary_label, line=f"{NOT_CHECKED_PREFIX}{reason}{by_hand}"
        )

    @classmethod
    def from_rendered(cls, *, text: str) -> tuple[SummaryRow, ...]:
        """
        :param text: Rows as :attr:`rendered` prints them, each ending its line.
        :return: Those rows.
        """
        rows: list[SummaryRow] = []
        for printed_line in text.splitlines():
            if printed_line.startswith(DETAIL_INDENTATION):
                detail = printed_line.removeprefix(DETAIL_INDENTATION)
                rows[-1] = replace(rows[-1], details=(*rows[-1].details, detail))
                continue
            summary_label, _, line = printed_line.removeprefix(
                ROW_INDENTATION
            ).partition(":")
            rows.append(cls(summary_label=summary_label, line=line.lstrip()))
        return tuple(rows)

    @property
    def is_answer(self) -> bool:
        """
        Whether the row says what its step answered, not why it gave no answer.
        """
        return not self.line.startswith(NOT_CHECKED_PREFIX)

    @property
    def rendered(self) -> str:
        """
        The row as the summary prints it, indented and aligned with its other rows.
        """
        label = f"{self.summary_label + ':':<{SUMMARY_LABEL_WIDTH}}"
        return "\n".join(
            (
                f"{ROW_INDENTATION}{label} {self.line}",
                *(f"{DETAIL_INDENTATION}{detail}" for detail in self.details),
            )
        )


@dataclass(frozen=True, kw_only=True)
class StepRun:
    """
    One step of a session start, and the answer it will give.
    """

    step: SessionStartStep
    """
    The step that runs.
    """

    answer: Future[StepReport | None]
    """
    Its report, once it answers; never answered where the step was not started.
    """

    @classmethod
    def from_earlier_row(cls, *, step: SessionStartStep, row: SummaryRow) -> StepRun:
        """
        :param step: The step that answered in an earlier run.
        :param row: The row it answered then.
        :return: The step with that answer, not run again.
        """
        answer: Future[StepReport | None] = Future()
        answer.set_result(StepReport(line=row.line, details=row.details))
        return cls(step=step, answer=answer)

    @property
    def local_instructions(self) -> str | None:
        """
        The step's section of the local instructions, ``None`` where it has none or gave
        no answer.
        """
        if (
            not self.answer.done()
            or self.answer.cancelled()
            or self.answer.exception() is not None
        ):
            return None
        report = self.answer.result()
        return None if report is None else report.local_instructions

    def row(self, *, deadline_seconds: float) -> SummaryRow | None:
        """
        :param deadline_seconds: How long the run was waited for.
        :return: The step's row: its report, or why its subject was not checked;
            ``None`` where it answered without a line.
        """
        if not self.answer.done() or self.answer.cancelled():
            return SummaryRow.from_lateness(
                summary_label=self.step.summary_label,
                deadline_seconds=deadline_seconds,
                retry_command=self.step.retry_command,
            )
        error = self.answer.exception()
        if error is not None:
            return SummaryRow.from_failure(
                summary_label=self.step.summary_label,
                error=error,
                retry_command=self.step.retry_command,
            )
        report = self.answer.result()
        if report is None or report.line is None:
            return None
        return SummaryRow(
            summary_label=self.step.summary_label,
            line=report.line,
            details=report.details,
        )


# %% the runner


@dataclass(frozen=True, kw_only=True)
class SessionStart:
    """
    The session-start steps of a playbook.
    """

    playbook: Playbook
    """
    The playbook whose steps run.
    """

    @property
    def ordered_steps(self) -> list[SessionStartStep]:
        """
        The steps by phase, in playbook order within one.
        """
        return sorted(
            self.playbook.components_of(kind=SessionStartStep),
            key=lambda step: step.phase,
        )

    def run(
        self,
        *,
        project_root: Path,
        deadline_seconds: float,
        earlier_rows: tuple[SummaryRow, ...] = (),
        closing_instructions: str = "",
        local_instructions_paths: Sequence[Path] = (),
    ) -> tuple[SummaryRow, ...]:
        """
        Run the steps before the checks one after another, writing the local
        instructions as soon as their steps ran, then the checks at the same time, until
        the deadline; a step still running then is left to run on, but for one making
        its change.

        :param project_root: The checkout the session works in.
        :param deadline_seconds: How long the whole run is waited for.
        :param earlier_rows: The rows of an earlier run this one continues: a step
            before the checks that answered in it keeps its row and does not run again,
            but for those of :attr:`SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS`.
        :param closing_instructions: A section ending the local instructions, below the
            steps' own.
        :param local_instructions_paths: The files to write the local instructions to,
            each left as it is where there is no section; none writes them nowhere.
        :return: A row for each step with something to say, in :attr:`ordered_steps`
            order.
        """
        deadline = Deadline.after(seconds=deadline_seconds)
        executor = ThreadPoolExecutor()
        earlier_answers = {
            row.summary_label: row for row in earlier_rows if row.is_answer
        }
        steps = self.ordered_steps
        runs = self._run_in_turn(
            steps=[
                step
                for step in steps
                if step.phase <= SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS
            ],
            earlier_runs=[],
            earlier_answers=earlier_answers,
            deadline=deadline,
            executor=executor,
            project_root=project_root,
        )
        self._write_local_instructions(
            sections=(*(run.local_instructions for run in runs), closing_instructions),
            paths=local_instructions_paths,
        )
        runs = self._run_in_turn(
            steps=[
                step
                for step in steps
                if SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS
                < step.phase
                < SessionStartPhase.CHECK
            ],
            earlier_runs=runs,
            earlier_answers=earlier_answers,
            deadline=deadline,
            executor=executor,
            project_root=project_root,
        )
        runs = self._run_together(
            checks=[step for step in steps if step.phase is SessionStartPhase.CHECK],
            earlier_runs=runs,
            deadline=deadline,
            executor=executor,
            project_root=project_root,
        )
        executor.shutdown(wait=False, cancel_futures=True)
        rows = (run.row(deadline_seconds=deadline_seconds) for run in runs)
        return tuple(row for row in rows if row is not None)

    @staticmethod
    def _run_in_turn(
        *,
        steps: Sequence[SessionStartStep],
        earlier_runs: Sequence[StepRun],
        earlier_answers: Mapping[str, SummaryRow],
        deadline: Deadline,
        executor: Executor,
        project_root: Path,
    ) -> list[StepRun]:
        """
        Run steps one after another; once the deadline has passed or a step was left
        running, no further one starts.

        :param steps: The steps to run.
        :param earlier_runs: The runs of the steps before them.
        :param earlier_answers: By its label, each row an earlier session-start run
            answered, which its step keeps, but for one whose section is needed again.
        :param deadline: When to stop waiting.
        :param executor: What the steps run on.
        :param project_root: The checkout the session works in.
        :return: The earlier runs, then those of *steps*.
        """
        runs = list(earlier_runs)
        for step in steps:
            if (
                step.phase is not SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS
                and step.summary_label in earlier_answers
            ):
                runs.append(
                    StepRun.from_earlier_row(
                        step=step, row=earlier_answers[step.summary_label]
                    )
                )
                continue
            is_late = deadline.has_passed or not all(run.answer.done() for run in runs)
            answer = (
                Future()
                if is_late
                else step.answer_by(
                    deadline=deadline, executor=executor, project_root=project_root
                )
            )
            runs.append(StepRun(step=step, answer=answer))
        return runs

    @staticmethod
    def _run_together(
        *,
        checks: Sequence[SessionStartStep],
        earlier_runs: Sequence[StepRun],
        deadline: Deadline,
        executor: Executor,
        project_root: Path,
    ) -> list[StepRun]:
        """
        Run checks at the same time. A step left running before them, or a passed
        deadline, starts no check but those that outlast the deadline, which are waited
        for.

        :param checks: The checks to run.
        :param earlier_runs: The runs of the steps before them.
        :param deadline: When to stop waiting.
        :param executor: What the checks that end at the deadline run on.
        :param project_root: The checkout the session works in.
        :return: The earlier runs, then those of *checks*.
        """
        is_late = deadline.has_passed or not all(
            run.answer.done() for run in earlier_runs
        )
        # Hanging checks can fill the shared pool, so a check that is waited for past the
        # deadline has a thread no other check can take.
        outlasting_executor = ThreadPoolExecutor(max_workers=max(1, len(checks)))
        check_runs = [
            StepRun(
                step=step,
                answer=Future()
                if is_late and not step.outlasts_deadline
                else (
                    outlasting_executor if step.outlasts_deadline else executor
                ).submit(step.run, project_root=project_root),
            )
            for step in checks
        ]
        deadline.wait_for(*(run.answer for run in check_runs))
        wait([run.answer for run in check_runs if run.step.outlasts_deadline])
        outlasting_executor.shutdown()
        return [*earlier_runs, *check_runs]

    @staticmethod
    def _write_local_instructions(
        *, sections: Iterable[str | None], paths: Sequence[Path]
    ) -> None:
        """
        Write the local instructions, or leave them as they are where there is no
        section.

        :param sections: The sections in order, an absent one ``None`` or empty.
        :param paths: The files to write them to.
        """
        written = "\n".join(section for section in sections if section)
        if not written:
            return
        for path in paths:
            TextFile(path=path, keeps_undecodable_bytes=True).write(text=written)


# %% the command line

app = App(help=__doc__)
"""
The command, which prints the summary rows of the project's session-start steps.
"""


@app.default
def start_session(
    deadline_seconds: float = 20.0,
    continues_earlier_run: bool = False,
    *,
    closing_instructions: Path | None = None,
    written_copy: Path | None = None,
) -> NoReturn:
    """
    Run the project's session-start steps and print their rows; whatever a step or a
    process it starts writes to standard output goes to standard error, and a step still
    running at the deadline is not waited for, unless it is making a change or outlasts
    the deadline.

    :param deadline_seconds: How long the whole run is waited for.
    :param continues_earlier_run: Whether standard input holds the rows an earlier run
        printed, whose answers this one keeps, as :meth:`SessionStart.run` says.
    :param closing_instructions: A file whose text ends the project's local instructions,
        below the steps' own sections; without it they are left as they are, since only
        the caller knows what else they hold.
    :param written_copy: A file to write the same text to, left as it is where the local
        instructions are.
    """
    earlier_rows = (
        SummaryRow.from_rendered(text=sys.stdin.buffer.read().decode("utf-8"))
        if continues_earlier_run
        else ()
    )
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    sys.stdout.flush()
    summary = os.fdopen(
        os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n"
    )
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    session_start = SessionStart(
        playbook=PlaybookFile(project_root=project_root).read()
    )
    with InterruptibleThreads(time_to_end=timedelta(seconds=1)):
        rows = session_start.run(
            project_root=project_root,
            deadline_seconds=deadline_seconds,
            earlier_rows=earlier_rows,
            closing_instructions=(
                ""
                if closing_instructions is None
                else TextFile(
                    path=closing_instructions, keeps_undecodable_bytes=True
                ).read()
            ),
            local_instructions_paths=(
                ()
                if closing_instructions is None
                else tuple(
                    path
                    for path in (
                        project_root / ProjectLocation.LOCAL_INSTRUCTIONS,
                        written_copy,
                    )
                    if path is not None
                )
            ),
        )
    summary.write("".join(f"{row.rendered}\n" for row in rows))
    summary.flush()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(StackExitCode.SUCCESS)


if __name__ == "__main__":
    # Under ``python -m`` this file runs as ``__main__``, a second copy of the module;
    # the playbook's steps subclass the classes of the module itself, so run its app.
    importlib.import_module(__spec__.name).app()
