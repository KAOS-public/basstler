"""
Tests for :mod:`basstler.plan_site.dispatch_check`: whether every repository the plan
site publishes stores the token and starts the site's build.
"""

from __future__ import annotations

import json
import sys
import threading
from dataclasses import dataclass, replace
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.git.branch import Branch
from basstler.git.remote import Remote
from basstler.environment import EnvironmentFlag, GitHubCredentialVariable
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.client import GitHubAttemptReader, GitHubResponse, HttpMethod
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed, GitHubRequestTimedOut
from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.run_listing import RunListing
from basstler.github.states import CheckOutcome
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.personal_notes.fetched_notes import NotesFetch
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.git.personal_notes import PersonalNotesLocation
from basstler.plan_site import local_commands
from basstler.plan_site.dispatch_check import (
    UNVERIFIED_PREFIX,
    DispatchCheck,
    DispatchReading,
    DispatchNeverRan,
    DispatchResultPending,
    DispatchRunFailed,
    DispatchStartsBuild,
    DispatchStoppedStartingBuild,
    DispatchTokenMissing,
    FailureAfterSuccessCause,
    PushesStartNoRun,
    ReadRefusal,
    RecordedPlanSite,
    RepositoryDispatch,
    SecretState,
    TokenSecret,
    TokenStoredAfterFailure,
    UnreadableDispatch,
)
from basstler.plan_site.exceptions import NotesRepositoryUnresolvedError
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.logon_task import LogonTaskService, WindowsAccount
from basstler.plan_site.publication import PublicationOption
from basstler.plan_site.site_record import FetchedSiteRecord
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import DispatchWorkflow, PlanSiteSecret
from basstler.program_call import ProgramCall
from basstler.setup.report import CheckResult, CheckStatus
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.upstream_reviews.replay import ReplayingRestClient
from .test_hub import publish_notes

NOTES_REPOSITORY = Repository.parse(text="an-owner/a-repository")
"""
The notes repository whose dispatch is checked.
"""

OTHER_REPOSITORY = Repository.parse(text="an-owner/another-repository")
"""
A second repository the plan site publishes.
"""

NOTES_BRANCH = PersonalNotesSetting.BRANCH.default
"""
The notes branch the dispatch runs on.
"""


def dispatching_branch_of(repository: Repository) -> Branch[Repository]:
    """
    :param repository: A repository the plan site publishes.
    :return: The branch its dispatch runs on.
    """
    return Branch(repository=repository, name=NOTES_BRANCH)


def commit_path_of(repository: Repository) -> str:
    """
    :param repository: A repository the plan site publishes.
    :return: The REST path of its notes branch's latest commit.
    """
    return repository.latest_commit_path(branch=dispatching_branch_of(repository))


# %% recorded answers


@dataclass(kw_only=True)
class SecretAnsweringClient(GitHubAttemptReader):
    """
    Answers each secret's path with a recorded answer.
    """

    answers: dict[str, GitHubResponse]
    """
    The answer each path gets.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        return self.answers[path]


def refused(repository: Repository, status: HTTPStatus) -> GitHubResponse:
    """
    :param repository: The repository whose secret is asked for.
    :param status: The status GitHub refuses with.
    :return: The refusal.
    """
    return GitHubResponse(
        body=None,
        failure=GitHubRequestFailed(
            status=status,
            detail="",
            method=HttpMethod.GET,
            path=TokenSecret.path(repository=repository),
            credential_origin=CredentialProvider.CALLER,
        ),
    )


def runs_refused(repository: Repository, status: HTTPStatus) -> GitHubResponse:
    """
    :param repository: The repository whose dispatch runs are asked for.
    :param status: The status GitHub refuses with.
    :return: The refusal of a request made with the token in ``GH_TOKEN``.
    """
    return GitHubResponse(
        body=None,
        failure=GitHubRequestFailed.from_status(
            status=status,
            detail="",
            method=HttpMethod.GET,
            path=RunListing.path(branch=dispatching_branch_of(repository)),
            credential_origin=GitHubCredentialVariable.GH_TOKEN,
        ),
    )


def stored(secret: DatasetLocation) -> GitHubResponse:
    """
    :param secret: The recorded secret.
    :return: GitHub's answer with it.
    """
    return GitHubResponse(body=json.loads(secret.read_text(encoding="utf-8")))


def runs_replaying(
    listing: DatasetLocation, repository: Repository = NOTES_REPOSITORY
) -> ReplayingRestClient:
    """
    :param listing: The recorded run listing of the repository's notes branch.
    :param repository: The repository.
    :return: A client answering with that listing, and with a latest commit made
        when its first run started.
    """
    return ReplayingRestClient(
        responses={
            RunListing.path(branch=dispatching_branch_of(repository)): json.loads(
                listing.read_text(encoding="utf-8")
            ),
            commit_path_of(repository): json.loads(
                TextFile(path=DatasetLocation.NOTES_HEAD_DISPATCHED).read()
            ),
        }
    )


def dispatch_of(
    listing: DatasetLocation,
    secret: GitHubResponse,
    repository: Repository = NOTES_REPOSITORY,
) -> RepositoryDispatch:
    """
    :param listing: The recorded run listing of the repository's notes branch.
    :param secret: GitHub's answer for its token secret.
    :param repository: The repository.
    :return: Its dispatch, read from those answers.
    """
    return RepositoryDispatch.read(
        runs=runs_replaying(listing, repository),
        secrets=SecretAnsweringClient(
            answers={TokenSecret.path(repository=repository): secret}
        ),
        branch=dispatching_branch_of(repository),
    )


TOKEN_BEFORE_FAILURE = stored(DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE)
"""
A token set before the recorded failed dispatch run started.
"""


# %% one repository's dispatch


def test_a_stored_token_and_a_succeeded_run_start_the_build():
    """
    A stored token and a succeeded run start the build.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchStartsBuild)


def test_a_missing_token_is_reported_even_after_a_succeeded_run():
    """
    A missing token is reported even after a succeeded run.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    )

    assert isinstance(dispatch.state, DispatchTokenMissing)


def test_a_run_that_failed_with_the_stored_token_is_reported():
    """
    A run that failed with the stored token is reported.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchRunFailed)


def test_a_run_failing_after_an_earlier_success_is_told_apart():
    """
    A run failing after an earlier success is told apart.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchStoppedStartingBuild)


def test_a_run_that_has_not_ended_leaves_the_verdict_to_the_last_result():
    """
    A queued run says nothing of the token: the run that succeeded before it decides.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchStartsBuild)


@pytest.mark.parametrize(
    ("listing", "secret"),
    [
        (
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_REPLACED,
            DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE,
        ),
        (
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING,
            DatasetLocation.PLAN_SITE_TOKEN_STORED_AFTER_FAILURE,
        ),
        (
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_RETRIED,
            DatasetLocation.PLAN_SITE_TOKEN_STORED_AFTER_FAILURE,
        ),
    ],
    ids=["cancelled since", "token replaced since", "token replaced since a failure"],
)
def test_a_result_that_no_longer_tells_leaves_the_run_to_wait_for(listing, secret):
    """
    A run cancelled since, which may have run out of time, or a token stored since
    leaves only the queued run to tell whether the build starts.
    """
    assert isinstance(dispatch_of(listing, stored(secret)).state, DispatchResultPending)


def test_a_verdict_by_an_older_run_names_the_latest_and_how_it_stands():
    """
    A build that starts, as of an older run, still names the run that has not ended.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.describe().endswith(
        f"started 2026-10-03 11:00 UTC, is {CheckOutcome.PENDING} "
        f"({dispatch.latest_run.web_url})"
    )


@pytest.mark.parametrize(
    ("kept_runs", "expected"),
    [
        (slice(1, None), DispatchStoppedStartingBuild),
        (slice(1, 2), DispatchRunFailed),
    ],
    ids=["after a success", "alone"],
)
def test_a_cancelled_run_that_nothing_replaced_is_a_failure(kept_runs, expected):
    """
    GitHub cancels a run that exceeds its time limit, so a latest run that is cancelled
    did not start the build.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_REPLACED, TOKEN_BEFORE_FAILURE
    )

    unreplaced = replace(
        dispatch, runs=RunListing(workflow_runs=dispatch.runs.workflow_runs[kept_runs])
    )

    assert isinstance(unreplaced.state, expected)


def test_a_first_run_that_has_not_ended_is_not_a_failure():
    """
    While the only run is still running, the dispatch is unverified.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FIRST_RUNNING, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchResultPending)
    assert dispatch.status is CheckStatus.UNVERIFIED


def test_a_failure_before_a_run_that_has_not_ended_is_not_called_the_latest():
    """
    The failed run decides, and is told apart from the latest one.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_RETRIED, TOKEN_BEFORE_FAILURE
    )

    assert isinstance(dispatch.state, DispatchStoppedStartingBuild)
    assert (
        f"latest dispatch run with a result is {CheckOutcome.FAILURE} "
        f"({dispatch.deciding_run.web_url})"
    ) in dispatch.describe()


def test_a_run_failing_after_an_earlier_success_names_every_cause_to_look_for():
    """
    A run failing after an earlier success names every cause to look for.
    """
    description = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED, TOKEN_BEFORE_FAILURE
    ).describe()

    assert [cause for cause in FailureAfterSuccessCause if cause in description] == (
        list(FailureAfterSuccessCause)
    )


def test_a_run_failing_after_an_earlier_success_links_that_success():
    """
    A failure after an earlier success links that success's page.
    """
    listing = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED
    latest_success = RunListing.read(
        client=runs_replaying(listing),
        repository=NOTES_REPOSITORY,
        branch_name=NOTES_BRANCH,
    ).latest_success(workflow=DispatchWorkflow.location)

    assert (
        latest_success.web_url in dispatch_of(listing, TOKEN_BEFORE_FAILURE).describe()
    )


def test_a_token_set_after_the_failed_run_waits_for_the_next_push():
    """
    A token set after the latest failed run is stored after failure.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
        stored(DatasetLocation.PLAN_SITE_TOKEN_STORED_AFTER_FAILURE),
    )

    assert isinstance(dispatch.state, TokenStoredAfterFailure)


def test_a_dispatch_that_never_ran_is_reported():
    """
    A dispatch that never ran is reported.
    """
    dispatch = dispatch_of(DatasetLocation.WORKFLOW_RUNS_NONE, TOKEN_BEFORE_FAILURE)

    assert isinstance(dispatch.state, DispatchNeverRan)


@pytest.mark.parametrize(
    ("listing", "expected"),
    [
        (DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, DispatchStartsBuild),
        (
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
            DispatchRunFailed,
        ),
    ],
)
def test_a_secret_that_cannot_be_read_leaves_the_verdict_to_the_runs(listing, expected):
    """
    A secret that cannot be read leaves the verdict to the runs.
    """
    dispatch = dispatch_of(listing, refused(NOTES_REPOSITORY, HTTPStatus.FORBIDDEN))

    assert isinstance(dispatch.state, expected)


def test_a_failed_run_is_linked():
    """
    The latest failed run's page is linked.
    """
    listing = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED
    latest = RunListing.read(
        client=runs_replaying(listing),
        repository=NOTES_REPOSITORY,
        branch_name=NOTES_BRANCH,
    ).latest(workflow=DispatchWorkflow.location)

    assert latest.web_url in dispatch_of(listing, TOKEN_BEFORE_FAILURE).describe()


def test_every_failed_run_is_counted():
    """
    Every failed run in the listing is counted.
    """
    listing = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED
    recorded = RunListing.read(
        client=runs_replaying(listing),
        repository=NOTES_REPOSITORY,
        branch_name=NOTES_BRANCH,
    )

    dispatch = dispatch_of(listing, TOKEN_BEFORE_FAILURE)

    assert dispatch.runs.count(outcome=CheckOutcome.FAILURE) == len(
        recorded.workflow_runs
    )


def test_a_failed_run_reports_the_dispatch_run_history():
    """
    A failed run reports the dispatch run history.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.run_history in dispatch.describe()


def test_a_missing_token_says_how_to_store_it():
    """
    A missing token says how to store it.
    """
    description = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    ).describe()

    assert (
        f"gh secret set {PlanSiteSecret.TOKEN} --repo {NOTES_REPOSITORY.full_name}"
        in description
    )


def test_a_missing_token_reports_the_dispatch_run_history():
    """
    A missing token reports the dispatch run history.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    )

    assert dispatch.run_history in dispatch.describe()


def test_a_failed_run_says_whether_the_token_is_stored():
    """
    A failed run says whether the token is stored.
    """
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.token.describe(repository=NOTES_REPOSITORY) in dispatch.describe()


def reading_with_runs_refused(status: HTTPStatus) -> DispatchReading:
    """
    :param status: The status GitHub refuses the notes repository's runs with.
    :return: What reading its dispatch found.
    """
    refusing = SecretAnsweringClient(
        answers={
            RunListing.path(
                branch=dispatching_branch_of(NOTES_REPOSITORY)
            ): runs_refused(NOTES_REPOSITORY, status)
        }
    )
    return DispatchReading.read(
        runs=refusing,
        secrets=refusing,
        branch=dispatching_branch_of(NOTES_REPOSITORY),
    )


def test_runs_that_cannot_be_read_leave_the_dispatch_unverified():
    """
    Runs that cannot be read leave the dispatch unverified.
    """
    reading = reading_with_runs_refused(HTTPStatus.UNAUTHORIZED)

    assert isinstance(reading, UnreadableDispatch)
    assert reading.status is CheckStatus.UNVERIFIED


def test_a_rejected_session_token_is_named_and_told_apart_from_the_secret():
    """
    A rejected session token is reported by the failure and told apart from the secret.
    """
    reading = reading_with_runs_refused(HTTPStatus.UNAUTHORIZED)

    description = reading.describe()

    assert reading.failure.error_message() in description
    assert PlanSiteSecret.TOKEN in description


# %% the clone's own repository is judged


def starting_the_build(repository: Repository) -> RepositoryDispatch:
    """
    :param repository: The repository.
    :return: Its dispatch, which starts the build.
    """
    return dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
        TOKEN_BEFORE_FAILURE,
        repository,
    )


def missing_the_token(repository: Repository) -> RepositoryDispatch:
    """
    :param repository: The repository.
    :return: Its dispatch, which stores no token.
    """
    return dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
        refused(repository, HTTPStatus.NOT_FOUND),
        repository,
    )


def unreadable(repository: Repository) -> UnreadableDispatch:
    """
    :param repository: The repository.
    :return: Its dispatch, whose runs GitHub refuses to list.
    """
    refusing = SecretAnsweringClient(
        answers={
            RunListing.path(branch=dispatching_branch_of(repository)): runs_refused(
                repository, HTTPStatus.FORBIDDEN
            )
        }
    )
    return DispatchReading.read(
        runs=refusing,
        secrets=refusing,
        branch=dispatching_branch_of(repository),
    )


def test_the_own_repository_starting_the_build_is_ok():
    """
    The own repository starting the build is ok.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[],
    )

    assert check.result().status is CheckStatus.OK


def test_the_own_repository_missing_the_token_needs_setup():
    """
    The own repository missing the token needs setup.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=missing_the_token(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[],
    )

    assert check.result().status is CheckStatus.NEEDS_SETUP


def test_the_own_repository_is_judged_whatever_the_others_are():
    """
    The own repository is judged whatever the others are.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[missing_the_token(OTHER_REPOSITORY)],
    )

    assert check.result().status is CheckStatus.OK


def test_the_verdict_names_only_the_own_repository():
    """
    The verdict names only the own repository.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=missing_the_token(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[missing_the_token(OTHER_REPOSITORY)],
    )

    detail = check.result().detail

    assert NOTES_REPOSITORY.full_name in detail
    assert OTHER_REPOSITORY.full_name not in detail


def test_a_token_waiting_for_the_next_push_is_not_verified():
    """
    A token waiting for the next push is not verified.
    """
    result = DispatchCheck(
        own_repository_dispatch_reading=dispatch_of(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
            stored(DatasetLocation.PLAN_SITE_TOKEN_STORED_AFTER_FAILURE),
        ),
        other_repositories_dispatch_readings=[],
    ).result()

    assert result.status is CheckStatus.UNVERIFIED
    assert result.detail.startswith(UNVERIFIED_PREFIX)


def test_a_private_own_repository_is_pointed_at_the_local_site_instead():
    """
    The published site leaves a private repository's plans out, so its row informs
    rather than asks for a publication it would never show.
    """
    result = DispatchCheck(
        own_repository_dispatch_reading=missing_the_token(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[],
        own_repository_visibility=RepositoryVisibility.PRIVATE,
    ).result()

    assert result.status is CheckStatus.INFORMATIONAL
    assert LocalSiteRecommendation.text in result.detail


def test_an_own_repository_of_unknown_visibility_is_judged_by_its_dispatch():
    """
    Without knowing it is private, the row asks for what the published site needs.
    """
    result = DispatchCheck(
        own_repository_dispatch_reading=missing_the_token(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[],
        own_repository_visibility=RepositoryVisibility.UNREADABLE,
    ).result()

    assert result.status is CheckStatus.NEEDS_SETUP


# %% another private repository points at the local site


@pytest.fixture
def installed_local_site(tmp_path: Path) -> LogonTaskService:
    """
    The local site's service, installed for the user running the check.
    """
    return LogonTaskService(
        command=ProgramCall(
            program=sys.executable, arguments=("-m", local_commands.__name__)
        ),
        directory=tmp_path / "task",
        account=WindowsAccount(login="ada", domain="WORKSTATION"),
    )


def test_another_private_repository_recommends_the_local_site_outside_the_cloud(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A public clone's own verdict still recommends the local site, which alone shows a
    private repository's plans, naming that repository.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[starting_the_build(OTHER_REPOSITORY)],
        private_other_repositories=[OTHER_REPOSITORY],
    )

    result = check.result()

    assert result.status is CheckStatus.OK
    assert OTHER_REPOSITORY.full_name in result.detail
    assert LocalSiteRecommendation.text in result.detail


def test_another_private_repository_recommends_nothing_in_a_cloud_session(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A cloud session's computer is not the user's, so nothing is recommended there.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)
    own = starting_the_build(NOTES_REPOSITORY)
    check = DispatchCheck(
        own_repository_dispatch_reading=own,
        other_repositories_dispatch_readings=[starting_the_build(OTHER_REPOSITORY)],
        private_other_repositories=[OTHER_REPOSITORY],
    )

    assert check.result() == CheckResult(status=CheckStatus.OK, detail=own.describe())


def test_another_private_repository_recommends_nothing_once_the_local_site_is_installed(
    monkeypatch: pytest.MonkeyPatch, installed_local_site: LogonTaskService
):
    """
    Another private repository recommends nothing once the local site is installed.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    own = starting_the_build(NOTES_REPOSITORY)
    check = DispatchCheck(
        own_repository_dispatch_reading=own,
        other_repositories_dispatch_readings=[starting_the_build(OTHER_REPOSITORY)],
        private_other_repositories=[OTHER_REPOSITORY],
        installed_local_site=installed_local_site,
    )

    assert check.result() == CheckResult(status=CheckStatus.OK, detail=own.describe())


def test_public_other_repositories_recommend_nothing(monkeypatch: pytest.MonkeyPatch):
    """
    Public other repositories recommend nothing.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    own = starting_the_build(NOTES_REPOSITORY)
    check = DispatchCheck(
        own_repository_dispatch_reading=own,
        other_repositories_dispatch_readings=[starting_the_build(OTHER_REPOSITORY)],
    )

    assert check.result() == CheckResult(status=CheckStatus.OK, detail=own.describe())


# %% every other repository is informational


def test_every_other_repository_has_one_informational_row():
    """
    Every other repository has one informational row.
    """
    others = [
        starting_the_build(OTHER_REPOSITORY),
        missing_the_token(Repository.parse(text="an-owner/a-third-repository")),
    ]
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=others,
    )

    assert check.other_results() == [
        CheckResult(status=CheckStatus.INFORMATIONAL, detail=other.describe())
        for other in others
    ]


def test_another_repository_missing_the_token_stays_informational_and_says_so():
    """
    Another repository missing the token stays informational and says so.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[missing_the_token(OTHER_REPOSITORY)],
    )

    (row,) = check.other_results()

    assert row.status is CheckStatus.INFORMATIONAL
    assert row.detail == missing_the_token(OTHER_REPOSITORY).describe()


def test_another_repository_that_cannot_be_read_is_not_a_fault():
    """
    Another repository that cannot be read is not a fault.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[unreadable(OTHER_REPOSITORY)],
    )

    (row,) = check.other_results()

    assert row.status is CheckStatus.INFORMATIONAL
    assert row.detail == unreadable(OTHER_REPOSITORY).describe()
    assert check.result().status is CheckStatus.OK


def test_the_rows_are_the_verdict_then_one_per_other_repository():
    """
    The rows are the verdict then one per other repository.
    """
    check = DispatchCheck(
        own_repository_dispatch_reading=starting_the_build(NOTES_REPOSITORY),
        other_repositories_dispatch_readings=[missing_the_token(OTHER_REPOSITORY)],
    )

    assert check.rows() == [check.result(), *check.other_results()]


# %% the repositories the hub lists


@pytest.fixture
def notes_location() -> PersonalNotesLocation:
    """:return: Notes kept on the fork checkout's ``origin``."""
    return PersonalNotesLocation(
        remote=RemoteName.ORIGIN,
        branch=NOTES_BRANCH,
        notes_path=(ProjectLocation.PERSONAL_NOTES_DOCUMENT).as_posix(),
    )


def notes_branch_of(
    fork_checkout: ForkCheckout, notes_location: PersonalNotesLocation
) -> RemoteBranch:
    """:return: The notes branch *notes_location* names, in the fork checkout."""
    return RemoteBranch(
        repository=Remote(
            git=GitCommandRunner(working_directory=fork_checkout.project_root),
            location=notes_location.remote,
        ),
        name=notes_location.branch,
    )


def test_without_a_hub_only_the_notes_repository_is_published(
    fork_checkout: ForkCheckout, notes_location: PersonalNotesLocation
):
    """
    A notes branch with no hub file publishes its own repository alone.
    """
    assert PlanHub.published_repositories(
        notes_branch=notes_branch_of(fork_checkout, notes_location),
        notes_repository=NOTES_REPOSITORY,
    ) == [NOTES_REPOSITORY]


def test_a_hub_that_cannot_be_read_does_not_publish_the_notes_repository_alone(
    fork_checkout: ForkCheckout, notes_location: PersonalNotesLocation, tmp_path: Path
):
    """
    The other repositories the hub lists are unknown, not none.
    """
    unreachable = replace(notes_location, remote=(tmp_path / "gone.git").as_uri())

    with pytest.raises(GitCommandFailed):
        PlanHub.published_repositories(
            notes_branch=notes_branch_of(fork_checkout, unreachable),
            notes_repository=NOTES_REPOSITORY,
        )


def test_every_repository_the_registry_s_hub_lists_is_published(
    fork_checkout: ForkCheckout,
    notes_location: PersonalNotesLocation,
    tmp_path: Path,
):
    """
    The registry's hub file, not the notes' own copy, lists what is published.
    """
    own_copy = PlanHub(
        registry=OTHER_REPOSITORY.full_name, repositories=[NOTES_REPOSITORY.full_name]
    )
    RemoteBranch(
        repository=Remote(
            git=GitCommandRunner(working_directory=fork_checkout.project_root),
            location=RemoteName.ORIGIN,
        ),
        name=NOTES_BRANCH,
    ).write(
        files={SiteProjectLocation.PLAN_HUB.as_posix(): own_copy.to_text()},
        message="List the hub",
    )
    registry_copy = PlanHub(
        registry=OTHER_REPOSITORY.full_name,
        repositories=[OTHER_REPOSITORY.full_name, NOTES_REPOSITORY.full_name],
    )
    publish_notes(
        tmp_path,
        OTHER_REPOSITORY,
        {Path(SiteProjectLocation.PLAN_HUB.name): registry_copy.to_text()},
    )

    assert PlanHub.published_repositories(
        notes_branch=notes_branch_of(fork_checkout, notes_location),
        notes_repository=NOTES_REPOSITORY,
        remote_root=str(tmp_path),
    ) == [NOTES_REPOSITORY, OTHER_REPOSITORY]


# %% reading the repositories at the same time


THIRD_REPOSITORY = Repository.parse(text="an-owner/a-third-repository")
"""
A third repository the plan site publishes.
"""

BARRIER_TIMEOUT_SECONDS = 10.0
"""
How long a read waits for the others before the test fails instead of hanging.
"""


@dataclass(kw_only=True)
class SimultaneousReadClient(GitHubAttemptReader):
    """
    Refuses every read, but only answers a repository's dispatch runs once the runs of
    every repository are being asked for, which only reads made at the same time reach.
    """

    barrier: threading.Barrier
    """
    Released once every repository's dispatch runs are asked for.
    """

    run_paths: set[str]
    """
    The path of each repository's dispatch runs.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        if path in self.run_paths:
            self.barrier.wait(BARRIER_TIMEOUT_SECONDS)
        return GitHubResponse(
            body=None,
            failure=GitHubRequestFailed.from_status(
                status=HTTPStatus.NOT_FOUND,
                detail="",
                method=HttpMethod.GET,
                path=path,
                credential_origin=CredentialProvider.CALLER,
            ),
        )


@dataclass(kw_only=True)
class PathAnsweringClient(SecretAnsweringClient):
    """
    Answers each path with a recorded answer, and every other path the same way.
    """

    other_answer: GitHubResponse
    """
    The answer of a path with no recorded one.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        """
        :meth:`SecretAnsweringClient.attempt_get`, with :attr:`other_answer` for a path
        with no recorded answer.
        """
        return self.answers.get(path, self.other_answer)


@dataclass(kw_only=True)
class RaisingClient(GitHubAttemptReader):
    """
    Raises on every read instead of answering.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        raise NotesRepositoryUnresolvedError(notes_remote="origin")


def test_every_repository_is_read_at_the_same_time():
    """
    The dispatch runs of every published repository are asked for together, and the
    readings keep the order of the repositories.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY, THIRD_REPOSITORY]
    client = SimultaneousReadClient(
        barrier=threading.Barrier(len(repositories)),
        run_paths={
            RunListing.path(branch=dispatching_branch_of(repository))
            for repository in repositories
        },
    )

    check = DispatchCheck.read(
        client=client,
        recorded=RecordedPlanSite(
            notes_branch=dispatching_branch_of(NOTES_REPOSITORY),
            other_repositories=repositories[1:],
        ),
    )

    assert [
        reading.repository
        for reading in [
            check.own_repository_dispatch_reading,
            *check.other_repositories_dispatch_readings,
        ]
    ] == repositories


@pytest.mark.parametrize("unanswered", [NOTES_REPOSITORY, OTHER_REPOSITORY], ids=str)
def test_a_repository_timing_out_beside_one_that_answers_is_not_verified(
    unanswered: Repository,
):
    """
    A read that times out while the other repository's answers is reported as that
    repository's own unread runs, never as a dispatch that works or never ran.
    """
    (answering,) = {NOTES_REPOSITORY, OTHER_REPOSITORY} - {unanswered}
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
        TOKEN_BEFORE_FAILURE,
        answering,
    )
    timeout = GitHubRequestTimedOut(
        method=HttpMethod.GET,
        path=RunListing.path(branch=dispatching_branch_of(unanswered)),
        reason="timed out",
    )
    answered_path = RunListing.path(branch=dispatching_branch_of(answering))
    client = PathAnsweringClient(
        answers={
            answered_path: runs_replaying(
                DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, answering
            ).attempt_get(path=answered_path),
            TokenSecret.path(repository=answering): TOKEN_BEFORE_FAILURE,
            commit_path_of(answering): stored(DatasetLocation.NOTES_HEAD_DISPATCHED),
        },
        other_answer=GitHubResponse(body=None, failure=timeout),
    )

    check = DispatchCheck.read(
        client=client,
        recorded=RecordedPlanSite(
            notes_branch=dispatching_branch_of(NOTES_REPOSITORY),
            other_repositories=[OTHER_REPOSITORY],
        ),
    )

    readings = {
        reading.repository: reading
        for reading in [
            check.own_repository_dispatch_reading,
            *check.other_repositories_dispatch_readings,
        ]
    }
    assert readings == {
        answering: dispatch,
        unanswered: UnreadableDispatch(repository=unanswered, failure=timeout),
    }
    assert readings[unanswered].status is CheckStatus.UNVERIFIED


@dataclass(frozen=True, kw_only=True)
class OneRefusedRead:
    """
    A check whose every read is answered but those of one kind.
    """

    check: DispatchCheck
    """
    The check read from those answers.
    """

    refusal: GitHubRequestFailed
    """
    Why the refused reads failed.
    """


def check_with_refused(refused_paths: list[str]) -> OneRefusedRead:
    """
    :param refused_paths: The paths GitHub refuses to answer.
    :return: The check of two public repositories starting the build, read with every
        other path answered.
    """
    answers = {}
    for repository in (NOTES_REPOSITORY, OTHER_REPOSITORY):
        runs_path = RunListing.path(branch=dispatching_branch_of(repository))
        answers[runs_path] = runs_replaying(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, repository
        ).attempt_get(path=runs_path)
        answers[TokenSecret.path(repository=repository)] = TOKEN_BEFORE_FAILURE
        answers[repository.api_path] = stored(DatasetLocation.REPOSITORY_NOT_FORK)
        answers[commit_path_of(repository)] = stored(
            DatasetLocation.NOTES_HEAD_DISPATCHED
        )
    refusal = GitHubRequestFailed(
        status=HTTPStatus.FORBIDDEN,
        detail="refused",
        method=HttpMethod.GET,
        path="a/path",
        credential_origin=CredentialProvider.CALLER,
    )
    client = PathAnsweringClient(
        answers={
            path: answer
            for path, answer in answers.items()
            if path not in refused_paths
        },
        other_answer=GitHubResponse(body=None, failure=refusal),
    )
    check = DispatchCheck.read(
        client=client,
        recorded=RecordedPlanSite(
            notes_branch=dispatching_branch_of(NOTES_REPOSITORY),
            other_repositories=[OTHER_REPOSITORY],
        ),
    )
    return OneRefusedRead(check=check, refusal=refusal)


def test_only_an_unread_visibility_is_said_beside_what_was_found():
    """
    Each repository's own row says it is not known to be private or public, and why.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY]
    read = check_with_refused([repository.api_path for repository in repositories])

    reason = ReadRefusal(failure=read.refusal).describe()
    assert [row.detail for row in read.check.rows()] == [
        f"{starting_the_build(repository).describe()}; whether {repository.full_name} "
        f"is private could not be read: {reason}"
        for repository in repositories
    ]
    assert read.check.result().status is CheckStatus.OK


def test_only_an_unread_secret_is_said_of_a_repository_starting_the_build():
    """
    Runs that succeed keep their verdict, and the row says the secret is not known.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY]
    read = check_with_refused(
        [TokenSecret.path(repository=repository) for repository in repositories]
    )

    unread = TokenSecret(state=SecretState.UNREADABLE, refusal=read.refusal)
    assert [row.detail for row in read.check.rows()] == [
        f"{starting_the_build(repository).describe()}; {unread.describe(repository=repository)}"
        for repository in repositories
    ]
    assert read.check.result().status is CheckStatus.OK


def test_an_unread_latest_commit_is_said_of_a_repository_starting_the_build():
    """
    Whether the latest push started a run is then not known, and the row says why.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY]
    read = check_with_refused(
        [commit_path_of(repository) for repository in repositories]
    )

    reason = ReadRefusal(failure=read.refusal).describe()
    started = [starting_the_build(repository).describe() for repository in repositories]
    assert [reason in description for description in started] == [False, False]
    assert [row.detail.endswith(reason) for row in read.check.rows()] == [True, True]


def test_a_repository_whose_runs_cannot_be_read_gives_one_reason():
    """
    Where nothing of a repository could be read, its row names the unread runs alone.
    """
    read = check_with_refused(
        [
            RunListing.path(branch=dispatching_branch_of(OTHER_REPOSITORY)),
            OTHER_REPOSITORY.api_path,
        ]
    )

    (row,) = read.check.other_results()

    assert (
        row.detail
        == UnreadableDispatch(
            repository=OTHER_REPOSITORY, failure=read.refusal
        ).describe()
    )


def test_a_read_that_raises_is_raised_not_turned_into_a_pass():
    """
    A read that raises instead of answering ends the check with that error.
    """
    with pytest.raises(NotesRepositoryUnresolvedError):
        DispatchCheck.read(
            client=RaisingClient(),
            recorded=RecordedPlanSite(
                notes_branch=dispatching_branch_of(NOTES_REPOSITORY),
                other_repositories=[OTHER_REPOSITORY],
            ),
        )


# %% what a clone's notes record


def test_a_notes_remote_off_github_cannot_be_checked(fork_checkout: ForkCheckout):
    """
    A notes remote off github cannot be checked.
    """
    notes = NotesFetch(
        project_root=fork_checkout.project_root, is_already_made=False
    ).answer()

    with pytest.raises(NotesRepositoryUnresolvedError):
        DispatchCheck.read_recorded(
            record=FetchedSiteRecord(notes=notes),
            client=SecretAnsweringClient(answers={}),
        )


def test_runs_that_cannot_be_read_are_reported_as_not_verified():
    """
    Runs that cannot be read are reported as not verified.
    """
    result = DispatchCheck(
        own_repository_dispatch_reading=reading_with_runs_refused(
            HTTPStatus.UNAUTHORIZED
        ),
        other_repositories_dispatch_readings=[],
    ).result()

    assert result.status is CheckStatus.UNVERIFIED
    assert result.detail.startswith(UNVERIFIED_PREFIX)


def test_the_recorded_site_repository_is_named_in_the_command():
    """
    The publication command names the site repository the notes branch records.
    """
    site = SiteRepository(repository=Repository(owner="An-Owner", name="a-site"))
    check = DispatchCheck(
        own_repository_dispatch_reading=dispatch_of(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
            refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
        ),
        other_repositories_dispatch_readings=[],
        site=site,
    )

    assert (
        f"{PublicationOption.SITE_REPOSITORY} {site.repository.full_name}"
        in check.result().detail
    )


# %% a read GitHub refused


def test_a_refusal_with_a_multi_line_body_is_reported_on_one_line():
    """
    A refusal whose body spans several lines still fits one report row.
    """
    failure = GitHubRequestFailed.from_status(
        status=HTTPStatus.FORBIDDEN,
        detail="first line\nsecond line",
        method=HttpMethod.GET,
        path=TokenSecret.path(repository=NOTES_REPOSITORY),
        credential_origin=CredentialProvider.CALLER,
    )

    assert "\n" not in ReadRefusal(failure=failure).describe()


# %% pushes that start no run


def dispatch_with_head(
    head: DatasetLocation,
    listing: DatasetLocation = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
) -> RepositoryDispatch:
    """
    :param head: The recorded latest commit of the notes branch.
    :param listing: The recorded run listing of that branch.
    :return: The repository's dispatch, read from those answers.
    """
    runs = runs_replaying(listing)
    runs.responses[commit_path_of(NOTES_REPOSITORY)] = json.loads(
        TextFile(path=head).read()
    )
    return RepositoryDispatch.read(
        runs=runs,
        secrets=SecretAnsweringClient(
            answers={
                TokenSecret.path(repository=NOTES_REPOSITORY): TOKEN_BEFORE_FAILURE
            }
        ),
        branch=dispatching_branch_of(NOTES_REPOSITORY),
    )


def test_a_push_that_started_its_run_leaves_the_build_starting():
    """
    A branch whose latest commit has its dispatch run starts the build.
    """
    dispatch = dispatch_with_head(DatasetLocation.NOTES_HEAD_DISPATCHED)

    assert isinstance(dispatch.state, DispatchStartsBuild)


def test_a_push_long_after_the_latest_run_started_no_build():
    """
    An old successful run does not hide that later pushes start none.
    """
    dispatch = dispatch_with_head(DatasetLocation.NOTES_HEAD_NOT_DISPATCHED)

    assert isinstance(dispatch.state, PushesStartNoRun)
    assert dispatch.status is CheckStatus.NEEDS_SETUP
    assert f"{NOTES_REPOSITORY.url}/actions" in dispatch.describe()
