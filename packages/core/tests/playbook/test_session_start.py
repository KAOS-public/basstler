"""
Tests for :mod:`basstler.playbook.session_start`: the playbook's session-start steps,
each answering one row of the summary whatever the step does.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from threading import Barrier

import pytest

import basstler.playbook.session_start
import basstler_testing
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.playbook.exceptions import ReportLineNotPrintable
from basstler.playbook.playbook import Playbook, PlaybookFile
from basstler.playbook.session_start import SessionStart, SummaryRow
from basstler.text_file import TextFile

from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.session_start_steps import (
    Check,
    LocalStep,
    RaisingStep,
    WaitingCheck,
)

CHECKS_DEADLINE_SECONDS = 0.5
"""
How long the tests wait for the checks, short so a check that never answers costs
little.
"""

# %% the order the steps run in


def test_the_local_steps_run_and_report_before_the_checks(tmp_path: Path):
    """
    A local step runs, and has its row, before a check listed ahead of it.
    """
    runs: list[str] = []
    check, local_step = Check("answered", runs), LocalStep("written", runs)
    rows = SessionStart(Playbook((check, local_step))).run(
        tmp_path, CHECKS_DEADLINE_SECONDS
    )
    assert (runs, rows) == (
        [local_step.summary_label, check.summary_label],
        (
            SummaryRow(local_step.summary_label, local_step.line),
            SummaryRow(check.summary_label, check.line),
        ),
    )


def test_the_checks_run_at_the_same_time(tmp_path: Path):
    """
    Two checks that each answer only while the other runs both answer.
    """
    barrier = Barrier(2, timeout=CHECKS_DEADLINE_SECONDS)
    checks = (WaitingCheck("met", waited_for=barrier),) * 2
    rows = SessionStart(Playbook(checks)).run(tmp_path, CHECKS_DEADLINE_SECONDS)
    assert rows == (SummaryRow(WaitingCheck.summary_label, "met"),) * 2


# %% a step that does not answer as it should


def test_a_step_that_raises_is_reported_not_checked_and_the_others_go_on(
    tmp_path: Path,
):
    """
    The step's error becomes its row, and the steps after it still answer.
    """
    raising_step = RaisingStep("never answered", error=LookupError("no notes branch"))
    check = Check("answered")
    rows = SessionStart(Playbook((raising_step, check))).run(
        tmp_path, CHECKS_DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_failure(raising_step.summary_label, raising_step.error),
        SummaryRow(check.summary_label, check.line),
    )


def test_a_step_reporting_more_than_one_line_is_reported_not_checked(tmp_path: Path):
    """
    A line that would break the summary's layout is refused as the step's error.
    """
    step = LocalStep("two\nlines")
    rows = SessionStart(Playbook((step,))).run(tmp_path, CHECKS_DEADLINE_SECONDS)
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
        tmp_path, CHECKS_DEADLINE_SECONDS
    )
    assert rows == (
        SummaryRow.from_lateness(hanging_check.summary_label, CHECKS_DEADLINE_SECONDS),
        SummaryRow(check.summary_label, check.line),
    )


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
            "--checks-deadline-seconds",
            str(CHECKS_DEADLINE_SECONDS),
        ),
        capture_output=True,
        encoding="utf-8",
        env={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(tmp_path),
            SearchPathVariable.IMPORT_PATH: str(
                Path(basstler_testing.__file__).parent.parent
            ),
        },
    )
    printing_step, writing_step, hanging_check, check = (
        PlaybookFile(tmp_path).read().components
    )
    rows = (
        SummaryRow(printing_step.summary_label, printing_step.line),
        SummaryRow(writing_step.summary_label, writing_step.line),
        SummaryRow.from_lateness(hanging_check.summary_label, CHECKS_DEADLINE_SECONDS),
        SummaryRow(check.summary_label, check.line),
    )
    assert (result.returncode, result.stdout) == (
        0,
        "".join(f"{row.rendered}\n" for row in rows),
    ), result.stderr
