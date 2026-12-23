"""
Tests for :mod:`basstler.setup.report`: reading check-setup.sh's rows back, and refusing
a report that is incomplete or comes from a failed run.
"""

from __future__ import annotations

import subprocess

import pytest

from basstler.exit_codes import SetupCheckExitCode
from basstler.setup.exceptions import CheckSetupFailedError
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    ReportRowField,
    RepositoryCheck,
    SetupCheckName,
    SetupReport,
)

from basstler_testing.constants.environment import ShellExitStatus

STANDARD_ERROR = "check-setup.sh: line 1: a-missing-command: command not found\n"
"""
What a failed check-setup.sh run printed to its standard error.
"""

# %% rows that repeat


def row(check: str, result: CheckResult) -> str:
    """
    :param check: The check the row reports on.
    :param result: What it reports.
    :return: The row as check-setup.sh prints it.
    """
    return f"{check}{ReportRowField.SEPARATOR}{result.fields}"


def every_check_reported(*left_out: SetupCheckName) -> list[str]:
    """
    :param left_out: The checks to print no row for.
    :return: One passing row for every other check, in the order they are declared.
    """
    return [
        row(check, CheckResult(status=CheckStatus.OK, detail=f"{check} is set up"))
        for check in SetupCheckName
        if check not in left_out
    ]


def finished(
    *rows: str,
    exit_code: int = SetupCheckExitCode.SUCCESS,
    standard_error: str = "",
) -> subprocess.CompletedProcess[str]:
    """
    :param rows: The rows the run printed, in order.
    :param exit_code: The status it exited with.
    :param standard_error: What it printed to its standard error.
    :return: A finished check-setup.sh run.
    """
    return subprocess.CompletedProcess(
        [], exit_code, "".join(f"{line}\n" for line in rows), standard_error
    )


# %% reading the rows


def test_every_repository_row_is_read_in_the_order_printed():
    """
    Every repository row is read in the order printed.
    """
    first = CheckResult(status=CheckStatus.INFORMATIONAL, detail="a-first repository")
    second = CheckResult(status=CheckStatus.INFORMATIONAL, detail="a-second repository")

    report = SetupReport.from_completed_process(
        process=finished(
            row(
                SetupCheckName.PLAN_SITE,
                CheckResult(status=CheckStatus.OK, detail="the own one"),
            ),
            row(RepositoryCheck.PLAN_SITE_REPOSITORY, first),
            row(RepositoryCheck.PLAN_SITE_REPOSITORY, second),
        ),
        requested_checks=frozenset({SetupCheckName.PLAN_SITE}),
    )

    assert report.repository_results == [first, second]


def test_a_repository_row_is_not_a_fixed_check():
    """
    A repository row is not a fixed check.
    """
    plan_site = CheckResult(status=CheckStatus.OK, detail="the own repository")

    report = SetupReport.from_completed_process(
        process=finished(
            row(SetupCheckName.PLAN_SITE, plan_site),
            row(
                RepositoryCheck.PLAN_SITE_REPOSITORY,
                CheckResult(
                    status=CheckStatus.INFORMATIONAL, detail="another repository"
                ),
            ),
        ),
        requested_checks=frozenset({SetupCheckName.PLAN_SITE}),
    )

    assert report.results == {SetupCheckName.PLAN_SITE: plan_site}


def test_a_report_of_every_check_is_read_whole():
    """
    A report of every check is read whole.
    """
    report = SetupReport.from_completed_process(
        process=finished(*every_check_reported())
    )

    assert set(report.results) == set(SetupCheckName)


def test_only_the_requested_checks_need_a_row():
    """
    Only the requested checks need a row.
    """
    notes_branch = CheckResult(status=CheckStatus.NEEDS_SETUP, detail="no notes branch")

    report = SetupReport.from_completed_process(
        process=finished(row(SetupCheckName.NOTES_BRANCH, notes_branch)),
        requested_checks=frozenset({SetupCheckName.NOTES_BRANCH}),
    )

    assert report.results == {SetupCheckName.NOTES_BRANCH: notes_branch}


# %% refusing a failed or incomplete report


@pytest.mark.parametrize(
    "exit_code",
    [
        SetupCheckExitCode.USAGE,
        SetupCheckExitCode.NOT_IN_REPOSITORY,
        ShellExitStatus.COMMAND_NOT_FOUND,
    ],
    ids=["usage", "not in a repository", "command not found"],
)
def test_a_run_exiting_with_no_report_status_is_refused_with_its_error(
    exit_code: int,
):
    """
    A run exiting with no report status is refused with its error.
    """
    with pytest.raises(CheckSetupFailedError) as refusal:
        SetupReport.from_completed_process(
            process=finished(
                *every_check_reported(),
                exit_code=exit_code,
                standard_error=STANDARD_ERROR,
            )
        )

    assert refusal.value.status == exit_code
    assert refusal.value.standard_error == STANDARD_ERROR


def test_a_report_missing_a_requested_row_is_refused():
    """
    A report missing a requested row is refused.
    """
    with pytest.raises(CheckSetupFailedError) as refusal:
        SetupReport.from_completed_process(
            process=finished(
                *every_check_reported(SetupCheckName.NOTES_BRANCH),
                standard_error=STANDARD_ERROR,
            )
        )

    assert refusal.value.missing_checks == [SetupCheckName.NOTES_BRANCH]
    assert refusal.value.standard_error == STANDARD_ERROR


@pytest.mark.parametrize(
    "unreadable_row",
    [
        row(
            "no_such_check",
            CheckResult(status=CheckStatus.OK, detail="an unknown check"),
        ),
        f"{SetupCheckName.NOTES_FILE}{ReportRowField.SEPARATOR}no-such-status"
        f"{ReportRowField.SEPARATOR}an unknown status",
        f"{SetupCheckName.NOTES_FILE}{ReportRowField.SEPARATOR}{CheckStatus.OK}",
    ],
    ids=["unknown check", "unknown status", "no detail"],
)
def test_a_report_with_an_unreadable_row_is_refused(unreadable_row: str):
    """
    A report with an unreadable row is refused.
    """
    with pytest.raises(CheckSetupFailedError) as refusal:
        SetupReport.from_completed_process(
            process=finished(*every_check_reported(), unreadable_row)
        )

    assert refusal.value.unreadable_rows == [unreadable_row]
