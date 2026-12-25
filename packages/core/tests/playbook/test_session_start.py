"""
Tests for :mod:`basstler.playbook.session_start`: the playbook's session-start steps,
each answering one row of the summary whatever the step does.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import Future, wait
from dataclasses import dataclass
from pathlib import Path
from threading import Barrier, Timer

import pytest

import basstler.playbook.session_start
import basstler_testing
from basstler.credential_redaction import CredentialRedaction
from basstler.environment import PythonVariable, SessionStartVariable
from basstler.exit_codes import INTERRUPTED_EXIT_STATUS
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.playbook.exceptions import ReportLineNotPrintable
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.session_start import (
    NOT_CHECKED_PREFIX,
    Deadline,
    SessionStart,
    StepReport,
    SummaryRow,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.interruption import InterruptedCommand
from basstler_testing.session_start_steps import (
    Check,
    CheckoutChange,
    InstructingStep,
    ListingCheck,
    LocalInstructionsReadingUpdate,
    LocalStep,
    RaisingStep,
    RepeatableWaitingStep,
    SilentStep,
    SlowCheck,
    PrintingStep,
    SlowUpdate,
    WaitingCheck,
    WaitingStep,
)

DEADLINE_SECONDS = 0.5
"""
How long the tests wait for the steps, short so a check that never answers costs little.
"""

LATE_ANSWER_SECONDS = 4 * DEADLINE_SECONDS
"""
When a step that should be left behind at the deadline answers after all.
"""

# %% the order the steps run in


def test_the_local_steps_run_and_report_before_the_checks(tmp_path: Path):
    """
    A local step runs, and has its row, before a check listed ahead of it.
    """
    runs: list[str] = []
    check, local_step = (
        Check(line="answered", runs=runs),
        LocalStep(line="written", runs=runs),
    )
    rows = SessionStart(playbook=Playbook(components=(check, local_step))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert (runs, rows) == (
        [local_step.summary_label, check.summary_label],
        (
            SummaryRow(summary_label=local_step.summary_label, line=local_step.line),
            SummaryRow(summary_label=check.summary_label, line=check.line),
        ),
    )


def test_the_checks_run_at_the_same_time(tmp_path: Path):
    """
    Two checks that each answer only while the other runs both answer.
    """
    barrier = Barrier(2, timeout=DEADLINE_SECONDS)
    checks = (WaitingCheck(line="met", waited_for=barrier),) * 2
    rows = SessionStart(playbook=Playbook(components=checks)).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert (
        rows == (SummaryRow(summary_label=WaitingCheck.summary_label, line="met"),) * 2
    )


def test_a_step_with_nothing_to_say_has_no_row(tmp_path: Path):
    """
    The summary goes from the row before it to the row after it.
    """
    silent_step, check = SilentStep(line="never said"), Check(line="answered")
    rows = SessionStart(playbook=Playbook(components=(silent_step, check))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert rows == (SummaryRow(summary_label=check.summary_label, line=check.line),)


# %% a step that does not answer as it should


def test_a_step_that_raises_is_reported_not_checked_and_the_others_go_on(
    tmp_path: Path,
):
    """
    The step's error becomes its row, and the steps after it still answer.
    """
    raising_step = RaisingStep(
        line="never answered", error=LookupError("no notes branch")
    )
    check = Check(line="answered")
    rows = SessionStart(playbook=Playbook(components=(raising_step, check))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_failure(
            summary_label=raising_step.summary_label, error=raising_step.error
        ),
        SummaryRow(summary_label=check.summary_label, line=check.line),
    )


def test_a_step_reporting_more_than_one_line_is_reported_not_checked(tmp_path: Path):
    """
    A line that would break the summary's layout is refused as the step's error.
    """
    step = LocalStep(line="two\nlines")
    rows = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_failure(
            summary_label=step.summary_label,
            error=ReportLineNotPrintable(line=step.line),
        ),
    )


@pytest.fixture
def hanging_check() -> Iterator[WaitingCheck]:
    """
    :return: A check that answers only once the test is over.
    """
    check = WaitingCheck(line="answered too late")
    yield check
    check.waited_for.set()


def test_a_check_not_answering_by_the_deadline_is_reported_not_checked(
    tmp_path: Path, hanging_check: WaitingCheck
):
    """
    The run ends at the deadline, with the late check's row saying so.
    """
    check = Check(line="answered")
    rows = SessionStart(playbook=Playbook(components=(hanging_check, check))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_lateness(
            summary_label=hanging_check.summary_label, deadline_seconds=DEADLINE_SECONDS
        ),
        SummaryRow(summary_label=check.summary_label, line=check.line),
    )


MORE_CHECKS_THAN_WORKERS = 33
"""
One more than the threads a pool has by default on any machine.
"""


def test_a_check_never_started_by_the_deadline_is_reported_not_checked(
    tmp_path: Path, hanging_check: WaitingCheck
):
    """
    A check still queued behind the others is as unanswered as one still running.
    """
    checks = (hanging_check,) * MORE_CHECKS_THAN_WORKERS

    rows = SessionStart(playbook=Playbook(components=checks)).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert rows == (
        (
            SummaryRow.from_lateness(
                summary_label=hanging_check.summary_label,
                deadline_seconds=DEADLINE_SECONDS,
            ),
        )
        * MORE_CHECKS_THAN_WORKERS
    )


@pytest.fixture
def hanging_local_step() -> Iterator[WaitingStep]:
    """
    :return: A local step that answers well after the deadline, so a run that waits for
        it fails instead of hanging.
    """
    step = WaitingStep(line="answered too late")
    release = Timer(LATE_ANSWER_SECONDS, step.waited_for.set)
    release.start()
    yield step
    release.cancel()
    step.waited_for.set()


def test_a_local_step_not_answering_by_the_deadline_ends_the_run_there(
    tmp_path: Path, hanging_local_step: WaitingStep
):
    """
    The deadline covers the local steps too: the run ends at it, and the steps that were
    still to come are reported not checked.
    """
    later_step, check = LocalStep(line="written"), Check(line="answered")
    rows = SessionStart(
        playbook=Playbook(components=(hanging_local_step, later_step, check))
    ).run(project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS)
    assert rows == tuple(
        SummaryRow.from_lateness(
            summary_label=step.summary_label, deadline_seconds=DEADLINE_SECONDS
        )
        for step in (hanging_local_step, later_step, check)
    )


@pytest.fixture
def hanging_repeatable_step() -> Iterator[RepeatableWaitingStep]:
    """
    :return: A step with a command, answering only once the test is over.
    """
    step = RepeatableWaitingStep(line="answered too late")
    yield step
    step.waited_for.set()


def test_a_step_still_running_at_the_deadline_names_its_command(
    tmp_path: Path, hanging_repeatable_step: RepeatableWaitingStep
):
    """
    What the step left undone can then be done by hand.
    """
    (row,) = SessionStart(playbook=Playbook(components=(hanging_repeatable_step,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert row == SummaryRow.from_lateness(
        summary_label=hanging_repeatable_step.summary_label,
        deadline_seconds=DEADLINE_SECONDS,
        retry_command=hanging_repeatable_step.retry_command,
    )


def test_a_check_outlasting_the_deadline_is_waited_for(
    tmp_path: Path, hanging_check: WaitingCheck
):
    """
    Its answer is its row, and a check beside it is still late at the deadline.
    """
    slow_check = SlowCheck(line="answered", seconds=2 * DEADLINE_SECONDS)

    rows = SessionStart(playbook=Playbook(components=(slow_check, hanging_check))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert rows == (
        SummaryRow(summary_label=slow_check.summary_label, line=slow_check.line),
        SummaryRow.from_lateness(
            summary_label=hanging_check.summary_label, deadline_seconds=DEADLINE_SECONDS
        ),
    )


def test_a_check_outlasting_the_deadline_answers_beside_more_hanging_checks_than_workers(
    tmp_path: Path,
):
    """
    Checks that hang well past the deadline do not keep it from starting, though they
    are listed first.
    """
    hanging_check = WaitingCheck(line="answered too late")
    release = Timer(5 * LATE_ANSWER_SECONDS, hanging_check.waited_for.set)
    release.start()
    slow_check = SlowCheck(line="answered", seconds=2 * DEADLINE_SECONDS)

    rows = SessionStart(
        playbook=Playbook(
            components=(*(hanging_check,) * MORE_CHECKS_THAN_WORKERS, slow_check)
        )
    ).run(project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS)
    is_released = hanging_check.waited_for.is_set()
    release.cancel()
    hanging_check.waited_for.set()

    assert not is_released
    assert rows[-1] == SummaryRow(
        summary_label=slow_check.summary_label, line=slow_check.line
    )


def test_a_check_outlasting_the_deadline_runs_after_a_late_local_step(
    tmp_path: Path, hanging_local_step: WaitingStep
):
    """
    The deadline passed before any check started, and only the others are given up.
    """
    slow_check = SlowCheck(line="answered", seconds=0)
    check = Check(line="never started")

    rows = SessionStart(
        playbook=Playbook(components=(hanging_local_step, slow_check, check))
    ).run(project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS)

    assert rows == (
        SummaryRow.from_lateness(
            summary_label=hanging_local_step.summary_label,
            deadline_seconds=DEADLINE_SECONDS,
        ),
        SummaryRow(summary_label=slow_check.summary_label, line=slow_check.line),
        SummaryRow.from_lateness(
            summary_label=check.summary_label, deadline_seconds=DEADLINE_SECONDS
        ),
    )


def wait_ending_early(deadline: Deadline, *answers: Future) -> None:
    """
    Stands in for :meth:`Deadline.wait_for`, giving up well before the deadline, as a
    coarse clock does by a moment.
    """
    wait(answers, timeout=DEADLINE_SECONDS)


def test_a_local_step_unanswered_by_a_wait_ending_early_ends_the_run_there(
    tmp_path: Path,
    hanging_local_step: WaitingStep,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    No step starts beside one still running, though the deadline does not read as
    passed.
    """
    monkeypatch.setattr(Deadline, "wait_for", wait_ending_early)
    runs: list[str] = []
    later_step, check = (
        LocalStep(line="written", runs=runs),
        Check(line="answered", runs=runs),
    )
    deadline_seconds = 60 * DEADLINE_SECONDS

    rows = SessionStart(
        playbook=Playbook(components=(hanging_local_step, later_step, check))
    ).run(project_root=tmp_path, deadline_seconds=deadline_seconds)

    assert (runs, rows) == (
        [],
        tuple(
            SummaryRow.from_lateness(
                summary_label=step.summary_label, deadline_seconds=deadline_seconds
            )
            for step in (hanging_local_step, later_step, check)
        ),
    )


# %% a step that changes the checkout


def test_a_change_of_the_checkout_that_has_begun_is_waited_for(tmp_path: Path):
    """
    Left halfway, it would go on writing files the user may be editing by then.

    Its row is the answer it gave, and no later step starts, since the deadline has
    passed.
    """
    change = CheckoutChange(line="changed", changing_seconds=2 * DEADLINE_SECONDS)
    runs: list[str] = []
    later_step, check = (
        SlowUpdate(line="written", runs=runs, seconds=0),
        Check(line="answered", runs=runs),
    )

    rows = SessionStart(playbook=Playbook(components=(change, later_step, check))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert TextFile(path=tmp_path / change.changed_file).read() == change.line
    assert (runs, rows) == (
        [],
        (
            SummaryRow(summary_label=change.summary_label, line=change.line),
            SummaryRow.from_lateness(
                summary_label=later_step.summary_label,
                deadline_seconds=DEADLINE_SECONDS,
            ),
            SummaryRow.from_lateness(
                summary_label=check.summary_label, deadline_seconds=DEADLINE_SECONDS
            ),
        ),
    )


def test_a_change_of_the_checkout_not_begun_by_the_deadline_never_begins(
    tmp_path: Path,
):
    """
    What prepares it is left behind at the deadline, and ends without changing anything.
    """
    change = CheckoutChange(line="changed", preparing_seconds=2 * DEADLINE_SECONDS)

    rows = SessionStart(playbook=Playbook(components=(change,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert rows == (
        SummaryRow.from_lateness(
            summary_label=change.summary_label, deadline_seconds=DEADLINE_SECONDS
        ),
    )
    assert change.prepared.wait(LATE_ANSWER_SECONDS)
    time.sleep(DEADLINE_SECONDS)
    assert not (tmp_path / change.changed_file).exists()


def test_a_preparation_that_raises_changes_nothing(tmp_path: Path):
    """
    The row names the error, as of any other step.
    """
    change = CheckoutChange(line="changed", preparing_seconds=-1)

    (row,) = SessionStart(playbook=Playbook(components=(change,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )

    assert row.line.startswith(NOT_CHECKED_PREFIX)
    assert not (tmp_path / change.changed_file).exists()


def test_what_a_step_lists_stands_below_its_row_s_line(tmp_path: Path):
    """
    A step that names several things lists each on a line of its own, indented further
    than the summary's rows.
    """
    step = ListingCheck(line="two of them:", details=("one", "another"))
    (row,) = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    line = SummaryRow(summary_label=step.summary_label, line=step.line).rendered
    assert row.rendered.splitlines() == [line, "    one", "    another"]


def test_a_listed_text_of_more_than_one_line_is_reported_not_checked(tmp_path: Path):
    """
    What a step lists is refused as its line is, when it would break the layout.
    """
    step = ListingCheck(line="one of them:", details=("two\nlines",))
    rows = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=tmp_path, deadline_seconds=DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_failure(
            summary_label=step.summary_label,
            error=ReportLineNotPrintable(line=step.details[0]),
        ),
    )


@pytest.mark.parametrize(
    ("answered", "printed"),
    [
        ("a\ttab", "a tab"),
        ("a\u00a0no-break space", "a no-break space"),
        ("a zero-width\u200b space", "a zero-width space"),
        ("a carriage return\r", "a carriage return"),
    ],
)
def test_a_text_a_service_answered_is_reported_without_what_does_not_print(
    answered: str, printed: str
):
    """
    A proxy's page in a refusal hides neither the refusal nor the remedy after it.
    """
    report = StepReport.from_text(text=f"refused: {answered}\n  {answered}\nthe remedy")

    assert report.line == f"refused: {printed}"
    assert [detail for detail in report.details if detail] == [
        f"  {printed}",
        "the remedy",
    ]


def test_a_failure_s_row_shows_no_credential():
    """
    The error a step raised may name a remote's whole URL, its token included.
    """
    token = "a-token-of-no-known-shape"
    error = LookupError(f"nothing at https://user:{token}@github.com/owner/project")
    row = SummaryRow.from_failure(summary_label="check", error=error)
    assert row.line == (
        f"{NOT_CHECKED_PREFIX}{CredentialRedaction(known_credentials=()).redacted(text=str(error))}"
    )
    assert token not in row.line


def test_every_row_s_line_starts_in_the_same_column():
    """
    Rows of labels of different lengths line up, as the summary's other lines do.
    """
    rows = (
        SummaryRow(summary_label="plan", line="tracked"),
        SummaryRow(summary_label="personal notes", line="tracked"),
    )
    assert len({row.rendered.index(row.line) for row in rows}) == 1


# %% a run that continues an earlier one


def test_a_change_an_earlier_run_reported_is_neither_lost_nor_made_again(
    tmp_path: Path,
):
    """
    The step would find nothing left to change and say so; a check is made again, for
    what it reads may have changed since.
    """
    runs: list[str] = []
    update = LocalStep(line="nothing to do", runs=runs)
    check = Check(line="ready", runs=runs)
    changed = SummaryRow(
        summary_label=update.summary_label, line="changed", details=("a file",)
    )

    rows = SessionStart(playbook=Playbook(components=(update, check))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        earlier_rows=(
            changed,
            SummaryRow(summary_label=check.summary_label, line="not ready"),
        ),
    )

    assert rows == (
        changed,
        SummaryRow(summary_label=check.summary_label, line=check.line),
    )
    assert runs == [check.summary_label]


def test_a_step_an_earlier_run_got_no_answer_from_runs_again(tmp_path: Path):
    """
    It may have failed for what was missing then.
    """
    step = LocalStep(line="done")

    rows = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        earlier_rows=(
            SummaryRow.from_failure(
                summary_label=step.summary_label, error=ImportError("gone")
            ),
        ),
    )

    assert rows == (SummaryRow(summary_label=step.summary_label, line=step.line),)


def test_printed_rows_are_read_back_as_they_were():
    """
    A label may be longer than its column, and a line may hold a colon.
    """
    rows = (
        SummaryRow(summary_label="checkout", line="changed: 2", details=("a: b", "c")),
        SummaryRow(summary_label="a label longer than its column", line="done"),
    )

    assert (
        SummaryRow.from_rendered(text="".join(f"{row.rendered}\n" for row in rows))
        == rows
    )


# %% the local instructions


@pytest.fixture
def local_instructions(tmp_path: Path) -> TextFile:
    """
    :return: The local instructions of the project the steps run in, not written yet.
    """
    return TextFile(path=tmp_path / ProjectLocation.LOCAL_INSTRUCTIONS)


def test_the_steps_sections_are_the_local_instructions_in_the_steps_order(
    local_instructions: TextFile, tmp_path: Path
):
    """
    An empty line separates the sections, and the closing instructions end them.
    """
    first, second = (
        InstructingStep(section="the rules\n"),
        InstructingStep(section="the notes\n"),
    )
    SessionStart(playbook=Playbook(components=(first, second))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
        closing_instructions="the plan\n",
    )
    assert local_instructions.read() == "the rules\n\nthe notes\n\nthe plan\n"


def test_the_local_instructions_are_written_before_anything_is_updated(
    local_instructions: TextFile, tmp_path: Path
):
    """
    An update that takes until the deadline leaves no session without them.
    """
    step = InstructingStep(section="the rules\n")
    update = LocalInstructionsReadingUpdate()
    rows = SessionStart(playbook=Playbook(components=(update, step))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
    )
    assert rows == (SummaryRow(summary_label=update.summary_label, line="the rules"),)


def test_a_step_with_a_section_and_a_line_has_a_row_too(
    local_instructions: TextFile, tmp_path: Path
):
    """
    A section takes nothing from the summary.
    """
    step = InstructingStep(section="the notes\n", line="loaded")
    rows = SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
    )
    assert rows == (SummaryRow(summary_label=step.summary_label, line="loaded"),)


def test_a_step_that_raises_leaves_only_its_own_section_out(
    local_instructions: TextFile, tmp_path: Path
):
    """
    The other sections are written, and the row says what was not checked.
    """
    raising_step = RaisingStep(line="never answered", error=LookupError("no notes"))
    rows = SessionStart(
        playbook=Playbook(
            components=(raising_step, InstructingStep(section="the rules\n"))
        )
    ).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
    )
    assert (local_instructions.read(), rows) == (
        "the rules\n",
        (
            SummaryRow.from_failure(
                summary_label=raising_step.summary_label, error=raising_step.error
            ),
        ),
    )


def test_local_instructions_no_step_has_a_section_of_are_left_as_they_are(
    local_instructions: TextFile, tmp_path: Path
):
    """
    A playbook without such steps never empties what a user wrote there.
    """
    local_instructions.write(text="written by hand\n")
    SessionStart(playbook=Playbook(components=(LocalStep(line="written"),))).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
    )
    assert local_instructions.read() == "written by hand\n"


def test_a_run_that_continues_an_earlier_one_writes_every_section_again(
    local_instructions: TextFile, tmp_path: Path
):
    """
    The file is written whole, though the earlier run already answered one step's row.
    """
    answered = InstructingStep(section="the notes\n", line="loaded")
    SessionStart(
        playbook=Playbook(components=(answered, InstructingStep(section="the rules\n")))
    ).run(
        project_root=tmp_path,
        deadline_seconds=DEADLINE_SECONDS,
        local_instructions_paths=(local_instructions.path,),
        earlier_rows=(
            SummaryRow(summary_label=answered.summary_label, line=answered.line),
        ),
    )
    assert local_instructions.read() == "the notes\n\nthe rules\n"


# %% the command


def test_the_command_continues_the_run_whose_rows_it_reads(tmp_path: Path):
    """
    The rows of the steps before the checks are printed as they were.
    """
    TextFile(path=tmp_path / ProjectLocation.PLAYBOOK).write(
        text=TextFile(
            path=PlaybookSnippet.SESSION_START_MISBEHAVING / ProjectLocation.PLAYBOOK
        ).read()
    )
    earlier = SummaryRow(
        summary_label=PrintingStep.summary_label, line="changed before"
    )

    result = subprocess.run(
        (
            sys.executable,
            "-m",
            basstler.playbook.session_start.__name__,
            "--continues-earlier-run",
            "--deadline-seconds",
            str(DEADLINE_SECONDS),
        ),
        input=f"{earlier.rendered}\n",
        capture_output=True,
        encoding="utf-8",
        env={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
            PythonVariable.IMPORT_PATH: Path(
                basstler_testing.__file__
            ).parent.parent.as_posix(),
        },
    )

    assert result.returncode == 0, result.stderr
    assert SummaryRow.from_rendered(text=result.stdout)[0] == earlier


def test_the_command_prints_only_the_rows_and_does_not_wait_for_a_late_check(
    tmp_path: Path,
):
    """
    What a step prints, or writes to standard output's descriptor itself or through a
    child process, stays out of the rows, and the command ends at the deadline though a
    check is still running.
    """
    TextFile(path=tmp_path / ProjectLocation.PLAYBOOK).write(
        text=TextFile(
            path=PlaybookSnippet.SESSION_START_MISBEHAVING / ProjectLocation.PLAYBOOK
        ).read()
    )
    result = subprocess.run(
        (
            sys.executable,
            "-m",
            basstler.playbook.session_start.__name__,
            "--deadline-seconds",
            str(DEADLINE_SECONDS),
        ),
        capture_output=True,
        encoding="utf-8",
        env={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
            PythonVariable.IMPORT_PATH: Path(
                basstler_testing.__file__
            ).parent.parent.as_posix(),
        },
    )
    printing_step, writing_step, hanging_check, check = (
        PlaybookFile(project_root=tmp_path).read().components
    )
    rows = (
        SummaryRow(summary_label=printing_step.summary_label, line=printing_step.line),
        SummaryRow(summary_label=writing_step.summary_label, line=writing_step.line),
        SummaryRow.from_lateness(
            summary_label=hanging_check.summary_label, deadline_seconds=DEADLINE_SECONDS
        ),
        SummaryRow(summary_label=check.summary_label, line=check.line),
    )
    assert (result.returncode, result.stdout) == (
        0,
        "".join(f"{row.rendered}\n" for row in rows),
    ), result.stderr


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no process group to interrupt"
)
@pytest.mark.parametrize("interruptions", [1, 2])
def test_an_interrupted_command_finishes_the_change_it_makes(
    interruptions: int, tmp_path: Path
):
    """
    Ctrl-C ends the command, but leaves no change of the checkout halfway.
    """
    TextFile(path=tmp_path / ProjectLocation.PLAYBOOK).write(
        text=TextFile(
            path=PlaybookSnippet.SESSION_START_SLOW_CHANGE / ProjectLocation.PLAYBOOK
        ).read()
    )
    (change,) = PlaybookFile(project_root=tmp_path).read().components

    interrupted = InterruptedCommand.run(
        [sys.executable, "-m", basstler.playbook.session_start.__name__],
        directory=tmp_path,
        environment={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: tmp_path.as_posix(),
            PythonVariable.IMPORT_PATH: Path(
                basstler_testing.__file__
            ).parent.parent.as_posix(),
        },
        is_underway=(tmp_path / change.begun_file).exists,
        interruptions=interruptions,
    )

    assert interrupted == InterruptedCommand(
        exit_status=INTERRUPTED_EXIT_STATUS, output=""
    )
    assert TextFile(path=tmp_path / change.changed_file).read() == change.line


@dataclass(frozen=True, kw_only=True)
class LocalInstructionsCommand:
    """
    The command in a project whose local instructions are from the last session.
    """

    playbook: PlaybookSnippet
    """
    The project's playbook.
    """

    project_root: Path
    """
    The project's root.
    """

    earlier: str = "from the last session\n"
    """
    What its local instructions hold before the command runs.
    """

    @property
    def local_instructions(self) -> TextFile:
        """
        The project's local instructions.
        """
        return TextFile(path=self.project_root / ProjectLocation.LOCAL_INSTRUCTIONS)

    @property
    def written_copy(self) -> TextFile:
        """
        Where the command is told to write the same text to.
        """
        return TextFile(path=self.project_root / "written.md")

    def run(self, *, closing_instructions: Path | None = None) -> None:
        """
        :param closing_instructions: The file the command ends the instructions with.
        """
        TextFile(path=self.project_root / ProjectLocation.PLAYBOOK).write(
            text=TextFile(path=self.playbook / ProjectLocation.PLAYBOOK).read()
        )
        self.local_instructions.write(text=self.earlier)
        result = subprocess.run(
            (
                sys.executable,
                "-m",
                basstler.playbook.session_start.__name__,
            ),
            capture_output=True,
            encoding="utf-8",
            env={
                **os.environ,
                ClaudeCodeVariable.PROJECT_DIRECTORY: self.project_root.as_posix(),
                PythonVariable.IMPORT_PATH: Path(
                    basstler_testing.__file__
                ).parent.parent.as_posix(),
                SessionStartVariable.LOCAL_INSTRUCTIONS_COPY: (
                    self.written_copy.path.as_posix()
                ),
                SessionStartVariable.CLOSING_INSTRUCTIONS: (
                    ""
                    if closing_instructions is None
                    else closing_instructions.as_posix()
                ),
            },
        )
        assert result.returncode == 0, result.stderr


def test_the_command_ends_the_local_instructions_with_the_file_it_is_given(
    tmp_path: Path,
):
    """
    The copy holds the same text.
    """
    command = LocalInstructionsCommand(
        project_root=tmp_path, playbook=PlaybookSnippet.SESSION_START_SECTION
    )
    closing = TextFile(path=tmp_path / "closing.md")
    closing.write(text="the plan\n")

    command.run(closing_instructions=closing.path)

    assert command.local_instructions.read() == "the rules\n\nthe plan\n"
    assert command.written_copy.read() == command.local_instructions.read()


def test_a_closing_section_that_is_no_utf_8_is_passed_on_as_it_is(tmp_path: Path):
    """
    A pull request's progress is loaded in whatever encoding it was saved.
    """
    command = LocalInstructionsCommand(
        project_root=tmp_path, playbook=PlaybookSnippet.EMPTY
    )
    closing = tmp_path / "closing.md"
    closing.write_bytes("un café\n".encode("latin-1"))

    command.run(closing_instructions=closing)

    assert command.local_instructions.path.read_bytes() == closing.read_bytes()


def test_the_command_leaves_local_instructions_without_a_section_as_they_are(
    tmp_path: Path,
):
    """
    An empty file is no section, and no copy says that something was written.
    """
    command = LocalInstructionsCommand(
        project_root=tmp_path, playbook=PlaybookSnippet.EMPTY
    )
    closing = TextFile(path=tmp_path / "closing.md")
    closing.write(text="")

    command.run(closing_instructions=closing.path)

    assert command.local_instructions.read() == command.earlier
    assert not command.written_copy.path.exists()


def test_the_command_run_by_hand_leaves_the_local_instructions_as_they_are(
    tmp_path: Path,
):
    """
    Only the session start knows the sections that end them, so without those it would
    drop a pull request's progress.
    """
    command = LocalInstructionsCommand(
        project_root=tmp_path, playbook=PlaybookSnippet.SESSION_START_SECTION
    )
    command.run()

    assert command.local_instructions.read() == command.earlier
