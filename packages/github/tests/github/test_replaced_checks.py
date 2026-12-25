"""
Tests for basstler.github.replaced_checks: which checks of a commit still count once a
later run of a cancelled workflow run ran them again.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from http import HTTPStatus

import pytest

from basstler.github.pull_request_models import CheckStatus
from basstler.github.replaced_checks import CommitCheckRuns, CommitWorkflowRun
from basstler.github.repository_access import (
    CommitReport,
    GitHubRepository,
    GitHubRepositoryPath,
)
from basstler.github.rest_models import RestCheckRun
from basstler.github.states import CheckOutcome, CombinedCheckState
from basstler.text_file import TextFile
from basstler_testing.constants.paths import RecordedCommitChecks
from basstler_testing.github.pull_request_samples import PullRequestHeadRepository
from basstler_testing.github.recorded_client import RecordedGitHubClient

# %% two runs of one workflow on one commit

EARLIER_SUITE = 101
"""
The check suite of the run that was started first.
"""

LATER_SUITE = 102
"""
The check suite of the run that was started after it.
"""

COMMIT = "6bc88cae5c035b8733863732e58d0d75a2f5a81d"
"""
The commit the checks ran on.
"""


def workflow_run(
    *,
    suite: int,
    workflow: int = 1,
    event: str = "pull_request",
    branch_name: str = "feature",
) -> CommitWorkflowRun:
    """
    :param suite: The check suite holding its checks, which also orders the runs.
    :param workflow: The workflow it ran.
    :param event: What started it.
    :param branch_name: The branch it ran for.
    :return: The run.
    """
    return CommitWorkflowRun(
        identifier=suite,
        commit=COMMIT,
        outcome=CheckOutcome.SUCCESS,
        check_suite_identifier=suite,
        workflow_identifier=workflow,
        event=event,
        branch_name=branch_name,
        run_number=suite,
    )


EARLIER_RUN = workflow_run(suite=EARLIER_SUITE)
"""
The run that was started first.
"""

LATER_RUN = workflow_run(suite=LATER_SUITE)
"""
The next run of the same workflow, for the same event.
"""


def check_run(
    *,
    name: str = "lint",
    outcome: CheckOutcome,
    suite: int | None,
    started_minute: int | None = None,
) -> RestCheckRun:
    """
    :param name: What the check calls itself.
    :param outcome: Where it stands.
    :param suite: The check suite holding it.
    :param started_minute: The minute it started in, by default later in a later suite.
    :return: The check run.
    """
    minute = (suite or 0) % 60 if started_minute is None else started_minute
    return RestCheckRun(
        name=name,
        outcome=outcome,
        target_url="",
        check_suite_identifier=suite,
        started_at=datetime(2026, 12, 20, 15, minute, tzinfo=UTC),
    )


CANCELLED = check_run(outcome=CheckOutcome.CANCELLED, suite=EARLIER_SUITE)
"""
A check the earlier run was cancelled in.
"""

PASSED_LATER = check_run(outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE)
"""
The same check, passed in the later run.
"""


def verdict(
    *check_runs: RestCheckRun,
    workflow_runs: tuple[CommitWorkflowRun, ...] = (LATER_RUN, EARLIER_RUN),
) -> CombinedCheckState:
    """
    :param check_runs: The check runs reported on the commit.
    :param workflow_runs: The workflow runs holding them.
    :return: The verdict over those that count.
    """
    commit_checks = CommitCheckRuns(check_runs=check_runs, workflow_runs=workflow_runs)
    return CheckStatus.over(results=commit_checks.counted).state


# %% a cancelled check a later run ran again


def test_a_cancelled_check_that_passed_in_a_later_run_no_longer_counts():
    """
    The later run says what the cancelled one did not get to.
    """
    assert verdict(PASSED_LATER, CANCELLED) is CombinedCheckState.SUCCESS


# %% checks that keep counting


@pytest.mark.parametrize("later_outcome", [CheckOutcome.SUCCESS, CheckOutcome.SKIPPED])
def test_a_check_that_failed_beside_cancelled_ones_still_fails(
    later_outcome: CheckOutcome,
):
    """
    A matrix job that failed cancels the others, whatever became of a later run.
    """
    checks = [
        check_run(name=name, outcome=outcome, suite=suite)
        for name, first in (
            ("test on 3.12", CheckOutcome.FAILURE),
            ("test on 3.13", CheckOutcome.CANCELLED),
        )
        for suite, outcome in ((EARLIER_SUITE, first), (LATER_SUITE, later_outcome))
    ]

    assert verdict(*checks) is CombinedCheckState.FAILURE


@pytest.mark.parametrize(
    "other_run",
    [
        workflow_run(suite=LATER_SUITE, workflow=2),
        workflow_run(suite=LATER_SUITE, event="push"),
        workflow_run(suite=LATER_SUITE, branch_name="another-feature"),
    ],
    ids=["workflow", "event", "branch"],
)
def test_a_check_of_the_same_name_in_another_kind_of_run_replaces_nothing(
    other_run: CommitWorkflowRun,
):
    """
    Two workflows, events or branches may each hold a job of one name.
    """
    assert (
        verdict(PASSED_LATER, CANCELLED, workflow_runs=(other_run, EARLIER_RUN))
        is CombinedCheckState.FAILURE
    )


@pytest.mark.parametrize("suite", [LATER_SUITE, None])
def test_a_check_of_the_same_name_from_another_app_replaces_nothing(suite: int | None):
    """
    A check another app reported belongs to no workflow run.
    """
    other_app = check_run(outcome=CheckOutcome.SUCCESS, suite=suite, started_minute=59)

    assert (
        verdict(other_app, CANCELLED, workflow_runs=(EARLIER_RUN,))
        is CombinedCheckState.FAILURE
    )


def test_a_later_run_that_skipped_the_check_replaces_nothing():
    """
    A skipped check tested nothing.
    """
    skipped = check_run(outcome=CheckOutcome.SKIPPED, suite=LATER_SUITE)

    assert verdict(skipped, CANCELLED) is CombinedCheckState.FAILURE


def test_a_later_run_that_skipped_one_of_two_checks_of_a_name_replaces_nothing():
    """
    Nothing tells which of the two the cancelled one was.
    """
    skipped = check_run(outcome=CheckOutcome.SKIPPED, suite=LATER_SUITE)

    assert verdict(PASSED_LATER, skipped, CANCELLED) is CombinedCheckState.FAILURE


def test_a_check_that_timed_out_beside_a_cancelled_one_still_fails():
    """
    A check that used up its time was not cancelled for the later run.
    """
    timed_out = check_run(
        name="test", outcome=CheckOutcome.TIMED_OUT, suite=EARLIER_SUITE
    )
    passed = check_run(name="test", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE)

    assert (
        verdict(PASSED_LATER, passed, CANCELLED, timed_out)
        is CombinedCheckState.FAILURE
    )


def test_a_check_still_running_in_the_cancelled_run_is_waited_for():
    """
    A check the cancellation has not reached may still fail, and no later run holds it.
    """
    running = check_run(
        name="deploy", outcome=CheckOutcome.PENDING, suite=EARLIER_SUITE
    )

    assert verdict(PASSED_LATER, CANCELLED, running) is CombinedCheckState.PENDING


def test_a_matrix_cancelled_before_it_was_expanded_still_fails():
    """
    Its expression names no job, so no later run is known to have run it.
    """
    matrix = check_run(
        name="test on ${{ matrix.python }}",
        outcome=CheckOutcome.CANCELLED,
        suite=EARLIER_SUITE,
    )

    assert verdict(PASSED_LATER, CANCELLED, matrix) is CombinedCheckState.FAILURE


def test_an_older_run_started_again_after_the_newer_passed_still_fails():
    """
    A run started again keeps its number and suite, so only the times tell that it was
    cancelled last.
    """
    cancelled_last = check_run(
        outcome=CheckOutcome.CANCELLED, suite=EARLIER_SUITE, started_minute=59
    )

    assert verdict(PASSED_LATER, cancelled_last) is CombinedCheckState.FAILURE


# %% reading a commit's verdict


def client_answering(
    check_runs: RecordedCommitChecks, *, lists_workflow_runs: bool = True
) -> RecordedGitHubClient:
    """
    :param check_runs: The check runs GitHub lists for :data:`COMMIT`.
    :param lists_workflow_runs: Whether it answers which workflow runs hold them.
    :return: A client answering the reads of the commit's verdict, refusing any other.
    """
    repository = PullRequestHeadRepository.FORK.value
    listings = {
        report: (
            f"/{repository.api_path}{GitHubRepositoryPath.COMMITS}/{COMMIT}/{report}"
            f"?per_page={GitHubRepository.page_size}"
        )
        for report in CommitReport
    }
    recorded = {
        listings[CommitReport.CHECK_RUNS]: check_runs,
        listings[CommitReport.STATUS]: RecordedCommitChecks.NO_STATUSES,
        repository.commit_runs_path(
            commit=COMMIT
        ): RecordedCommitChecks.WORKFLOW_RUNS_CANCELLED_THEN_PASSED,
    }
    if not lists_workflow_runs:
        del recorded[repository.commit_runs_path(commit=COMMIT)]
    return RecordedGitHubClient(
        pages={
            path: [json.loads(TextFile(path=recording.value).read())]
            for path, recording in recorded.items()
        },
        refusal=HTTPStatus.FORBIDDEN,
    )


def verdict_read_through(client: RecordedGitHubClient) -> CombinedCheckState:
    """
    :param client: What answers for GitHub.
    :return: The verdict over the checks of :data:`COMMIT`.
    """
    return GitHubRepository(
        repository=PullRequestHeadRepository.FORK.value, client=client
    ).check_state(commit=COMMIT)


def test_a_commit_whose_cancelled_checks_all_passed_later_reads_as_passing():
    """
    The recorded commit had two workflows cancelled and run again within a second.
    """
    client = client_answering(RecordedCommitChecks.CHECK_RUNS_CANCELLED_THEN_PASSED)

    assert verdict_read_through(client) is CombinedCheckState.SUCCESS


def test_cancelled_checks_count_where_the_workflow_runs_are_refused():
    """
    A token that may not read the workflow runs still reads the verdict.
    """
    client = client_answering(
        RecordedCommitChecks.CHECK_RUNS_CANCELLED_THEN_PASSED,
        lists_workflow_runs=False,
    )

    assert verdict_read_through(client) is CombinedCheckState.FAILURE


def test_the_workflow_runs_are_read_only_when_a_check_was_cancelled():
    """
    A commit without a cancelled check costs no further request.
    """
    client = client_answering(RecordedCommitChecks.ONE_CHECK_RUN_FAILING)

    verdict_read_through(client)

    assert (
        PullRequestHeadRepository.FORK.value.commit_runs_path(commit=COMMIT)
        not in client.reads
    )
