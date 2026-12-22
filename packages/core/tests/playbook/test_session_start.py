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
from pathlib import Path
from threading import Barrier, Timer

import pytest

import basstler.playbook.session_start
import basstler_testing
from basstler.credential_redaction import CredentialRedaction
from basstler.environment import PythonVariable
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
from basstler_testing.session_start_steps import (
    Check,
    CheckoutChange,
    ListingCheck,
    LocalStep,
    RaisingStep,
    SilentStep,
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
    check, local_step = Check("answered", runs), LocalStep("written", runs)
    rows = SessionStart(Playbook((check, local_step))).run(tmp_path, DEADLINE_SECONDS)
    assert (runs, rows) == (
        [local_step.summary_label, check.summary_label],
        (
            SummaryRow(local_step.summary_label, local_step.line),
            SummaryRow(check.summary_label, check.line),
        ),
    )


def test_the_rows_before_the_checks_are_answered_before_a_check_starts(tmp_path: Path):
    """
    A caller can go on once the steps that write are done, while the checks run.
    """
    runs: list[str] = []
    check, local_step = Check("answered", runs), LocalStep("written", runs)
    answered = SessionStart(Playbook((check, local_step))).answered_rows(
        tmp_path, DEADLINE_SECONDS
    )
    assert (next(answered), list(runs)) == (
        (SummaryRow(local_step.summary_label, local_step.line),),
        [local_step.summary_label],
    )
    assert list(answered) == [(SummaryRow(check.summary_label, check.line),)]


def test_the_checks_run_at_the_same_time(tmp_path: Path):
    """
    Two checks that each answer only while the other runs both answer.
    """
    barrier = Barrier(2, timeout=DEADLINE_SECONDS)
    checks = (WaitingCheck("met", waited_for=barrier),) * 2
    rows = SessionStart(Playbook(checks)).run(tmp_path, DEADLINE_SECONDS)
    assert rows == (SummaryRow(WaitingCheck.summary_label, "met"),) * 2


def test_a_step_with_nothing_to_say_has_no_row(tmp_path: Path):
    """
    The summary goes from the row before it to the row after it.
    """
    silent_step, check = SilentStep("never said"), Check("answered")
    rows = SessionStart(Playbook((silent_step, check))).run(tmp_path, DEADLINE_SECONDS)
    assert rows == (SummaryRow(check.summary_label, check.line),)


# %% a step that does not answer as it should


def test_a_step_that_raises_is_reported_not_checked_and_the_others_go_on(
    tmp_path: Path,
):
    """
    The step's error becomes its row, and the steps after it still answer.
    """
    raising_step = RaisingStep("never answered", error=LookupError("no notes branch"))
    check = Check("answered")
    rows = SessionStart(Playbook((raising_step, check))).run(tmp_path, DEADLINE_SECONDS)
    assert rows == (
        SummaryRow.from_failure(raising_step.summary_label, raising_step.error),
        SummaryRow(check.summary_label, check.line),
    )


def test_a_step_reporting_more_than_one_line_is_reported_not_checked(tmp_path: Path):
    """
    A line that would break the summary's layout is refused as the step's error.
    """
    step = LocalStep("two\nlines")
    rows = SessionStart(Playbook((step,))).run(tmp_path, DEADLINE_SECONDS)
    assert rows == (
        SummaryRow.from_failure(step.summary_label, ReportLineNotPrintable(step.line)),
    )


@pytest.fixture
def hanging_check() -> Iterator[WaitingCheck]:
    """
    :return: A check that answers only once the test is over.
    """
    check = WaitingCheck("answered too late")
    yield check
    check.waited_for.set()


def test_a_check_not_answering_by_the_deadline_is_reported_not_checked(
    tmp_path: Path, hanging_check: WaitingCheck
):
    """
    The run ends at the deadline, with the late check's row saying so.
    """
    check = Check("answered")
    rows = SessionStart(Playbook((hanging_check, check))).run(
        tmp_path, DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_lateness(hanging_check.summary_label, DEADLINE_SECONDS),
        SummaryRow(check.summary_label, check.line),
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

    rows = SessionStart(Playbook(checks)).run(tmp_path, DEADLINE_SECONDS)

    assert rows == (
        (SummaryRow.from_lateness(hanging_check.summary_label, DEADLINE_SECONDS),)
        * MORE_CHECKS_THAN_WORKERS
    )


@pytest.fixture
def hanging_local_step() -> Iterator[WaitingStep]:
    """
    :return: A local step that answers well after the deadline, so a run that waits for
        it fails instead of hanging.
    """
    step = WaitingStep("answered too late")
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
    later_step, check = LocalStep("written"), Check("answered")
    rows = SessionStart(Playbook((hanging_local_step, later_step, check))).run(
        tmp_path, DEADLINE_SECONDS
    )
    assert rows == tuple(
        SummaryRow.from_lateness(step.summary_label, DEADLINE_SECONDS)
        for step in (hanging_local_step, later_step, check)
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
    later_step, check = LocalStep("written", runs), Check("answered", runs)
    deadline_seconds = 60 * DEADLINE_SECONDS

    rows = SessionStart(Playbook((hanging_local_step, later_step, check))).run(
        tmp_path, deadline_seconds
    )

    assert (runs, rows) == (
        [],
        tuple(
            SummaryRow.from_lateness(step.summary_label, deadline_seconds)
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
    change = CheckoutChange("changed", changing_seconds=2 * DEADLINE_SECONDS)
    runs: list[str] = []
    later_step, check = SlowUpdate("written", runs, seconds=0), Check("answered", runs)

    rows = SessionStart(Playbook((change, later_step, check))).run(
        tmp_path, DEADLINE_SECONDS
    )

    assert TextFile(tmp_path / change.changed_file).read() == change.line
    assert (runs, rows) == (
        [],
        (
            SummaryRow(change.summary_label, change.line),
            SummaryRow.from_lateness(later_step.summary_label, DEADLINE_SECONDS),
            SummaryRow.from_lateness(check.summary_label, DEADLINE_SECONDS),
        ),
    )


def test_a_change_of_the_checkout_not_begun_by_the_deadline_never_begins(
    tmp_path: Path,
):
    """
    What prepares it is left behind at the deadline, and ends without changing anything.
    """
    change = CheckoutChange("changed", preparing_seconds=2 * DEADLINE_SECONDS)

    rows = SessionStart(Playbook((change,))).run(tmp_path, DEADLINE_SECONDS)

    assert rows == (SummaryRow.from_lateness(change.summary_label, DEADLINE_SECONDS),)
    assert change.prepared.wait(LATE_ANSWER_SECONDS)
    time.sleep(DEADLINE_SECONDS)
    assert not (tmp_path / change.changed_file).exists()


def test_a_preparation_that_raises_changes_nothing(tmp_path: Path):
    """
    The row names the error, as of any other step.
    """
    change = CheckoutChange("changed", preparing_seconds=-1)

    (row,) = SessionStart(Playbook((change,))).run(tmp_path, DEADLINE_SECONDS)

    assert row.line.startswith(NOT_CHECKED_PREFIX)
    assert not (tmp_path / change.changed_file).exists()


def test_what_a_step_lists_stands_below_its_row_s_line(tmp_path: Path):
    """
    A step that names several things lists each on a line of its own, indented further
    than the summary's rows.
    """
    step = ListingCheck("two of them:", details=("one", "another"))
    (row,) = SessionStart(Playbook((step,))).run(tmp_path, DEADLINE_SECONDS)
    line = SummaryRow(step.summary_label, step.line).rendered
    assert row.rendered.splitlines() == [line, "    one", "    another"]


def test_a_listed_text_of_more_than_one_line_is_reported_not_checked(tmp_path: Path):
    """
    What a step lists is refused as its line is, when it would break the layout.
    """
    step = ListingCheck("one of them:", details=("two\nlines",))
    rows = SessionStart(Playbook((step,))).run(tmp_path, DEADLINE_SECONDS)
    assert rows == (
        SummaryRow.from_failure(
            step.summary_label, ReportLineNotPrintable(step.details[0])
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
    report = StepReport.from_text(f"refused: {answered}\n  {answered}\nthe remedy")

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
    row = SummaryRow.from_failure("check", error)
    assert row.line == (
        f"{NOT_CHECKED_PREFIX}{CredentialRedaction(()).redacted(str(error))}"
    )
    assert token not in row.line


def test_every_row_s_line_starts_in_the_same_column():
    """
    Rows of labels of different lengths line up, as the summary's other lines do.
    """
    rows = (SummaryRow("plan", "tracked"), SummaryRow("personal notes", "tracked"))
    assert len({row.rendered.index(row.line) for row in rows}) == 1


# %% the command


def test_the_command_prints_only_the_rows_and_does_not_wait_for_a_late_check(
    tmp_path: Path,
):
    """
    What a step prints, or writes to standard output's descriptor itself or through a
    child process, stays out of the rows, and the command ends at the deadline though a
    check is still running.
    """
    TextFile(tmp_path / ProjectLocation.PLAYBOOK).write(
        TextFile(
            PlaybookSnippet.SESSION_START_MISBEHAVING / ProjectLocation.PLAYBOOK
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
        PlaybookFile(tmp_path).read().components
    )
    rows = (
        SummaryRow(printing_step.summary_label, printing_step.line),
        SummaryRow(writing_step.summary_label, writing_step.line),
        SummaryRow.from_lateness(hanging_check.summary_label, DEADLINE_SECONDS),
        SummaryRow(check.summary_label, check.line),
    )
    assert (result.returncode, result.stdout) == (
        0,
        "".join(f"{row.rendered}\n" for row in rows),
    ), result.stderr


def test_the_command_separates_the_checks_rows_when_asked(tmp_path: Path):
    """
    The empty line says every step before the checks is done, even where there is none.
    """
    TextFile(tmp_path / ProjectLocation.PLAYBOOK).write(
        TextFile(PlaybookSnippet.SESSION_START_CHECK / ProjectLocation.PLAYBOOK).read()
    )
    printed = subprocess.check_output(
        (
            sys.executable,
            "-m",
            basstler.playbook.session_start.__name__,
            "--separate-checks",
        ),
        encoding="utf-8",
        env={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
            PythonVariable.IMPORT_PATH: Path(
                basstler_testing.__file__
            ).parent.parent.as_posix(),
        },
    )
    (check,) = PlaybookFile(tmp_path).read().components
    row = SummaryRow(check.summary_label, check.line)
    assert printed == f"\n{row.rendered}\n"
