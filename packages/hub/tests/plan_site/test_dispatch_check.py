"""
Tests for :mod:`basstler.plan_site.dispatch_check`: whether every repository the plan
site publishes stores the token and starts the site's build.
"""

from __future__ import annotations

import json
import sys
import threading
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.git.remote import Remote
from basstler.environment import EnvironmentFlag, GitHubCredentialVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.client import GitHubAttemptReader, GitHubResponse, HttpMethod
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed, GitHubRequestTimedOut
from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.run_listing import RunListing
from basstler.github.states import CheckOutcome
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.personal_notes.branch import PersonalNotesLocation
from basstler.plan_site import dispatch_check, local_commands
from basstler.plan_site.dispatch_check import (
    UNVERIFIED_PREFIX,
    DispatchCheck,
    DispatchReading,
    DispatchState,
    FailureAfterSuccessCause,
    ReadRefusal,
    RepositoryDispatch,
    SecretState,
    TokenSecret,
    UnreadableDispatch,
)
from basstler.plan_site.exceptions import NotesRepositoryUnresolvedError
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.logon_task import LogonTaskService, WindowsAccount
from basstler.plan_site.publication import PublicationOption
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import DispatchWorkflow, PlanSiteSecret
from basstler.program_call import ProgramCall
from basstler.setup.report import CheckResult, CheckStatus
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.upstream_reviews.replay import ReplayingRestClient
from .test_hub import publish_notes

NOTES_REPOSITORY = Repository.parse("an-owner/a-repository")
"""
The notes repository whose dispatch is checked.
"""

OTHER_REPOSITORY = Repository.parse("an-owner/another-repository")
"""
A second repository the plan site publishes.
"""

NOTES_BRANCH = PersonalNotesSetting.BRANCH.default
"""
The notes branch the dispatch runs on.
"""

# %% recorded answers


@dataclass
class SecretAnsweringClient(GitHubAttemptReader):
    """
    Answers each secret's path with a recorded answer.
    """

    answers: dict[str, GitHubResponse]
    """
    The answer each path gets.
    """

    def attempt_get(self, path: str) -> GitHubResponse:
        return self.answers[path]


def refused(repository: Repository, status: HTTPStatus) -> GitHubResponse:
    """
    :param repository: The repository whose secret is asked for.
    :param status: The status GitHub refuses with.
    :return: The refusal.
    """
    return GitHubResponse(
        None,
        failure=GitHubRequestFailed(
            status=status,
            detail="",
            method=HttpMethod.GET,
            path=TokenSecret.path(repository),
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
        None,
        failure=GitHubRequestFailed.for_status(
            status=status,
            detail="",
            method=HttpMethod.GET,
            path=RunListing.path(repository, NOTES_BRANCH),
            credential_origin=GitHubCredentialVariable.GH_TOKEN,
        ),
    )


def stored(secret: DatasetLocation) -> GitHubResponse:
    """
    :param secret: The recorded secret.
    :return: GitHub's answer with it.
    """
    return GitHubResponse(json.loads(secret.read_text(encoding="utf-8")))


def runs_replaying(
    listing: DatasetLocation, repository: Repository = NOTES_REPOSITORY
) -> ReplayingRestClient:
    """
    :param listing: The recorded run listing of the repository's notes branch.
    :param repository: The repository.
    :return: A client answering with that listing.
    """
    return ReplayingRestClient(
        {
            RunListing.path(repository, NOTES_BRANCH): json.loads(
                listing.read_text(encoding="utf-8")
            )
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
        runs_replaying(listing, repository),
        SecretAnsweringClient({TokenSecret.path(repository): secret}),
        repository,
        NOTES_BRANCH,
    )


TOKEN_BEFORE_FAILURE = stored(DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE)
"""
A token set before the recorded failed dispatch run started.
"""


# %% one repository's dispatch


def test_a_stored_token_and_a_succeeded_run_start_the_build():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.state is DispatchState.STARTS_BUILD


def test_a_missing_token_is_reported_even_after_a_succeeded_run():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    )

    assert dispatch.state is DispatchState.TOKEN_MISSING


def test_a_run_that_failed_with_the_stored_token_is_reported():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.state is DispatchState.RUN_FAILED


def test_a_run_failing_after_an_earlier_success_is_told_apart():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.state is DispatchState.STOPPED_STARTING_BUILD


def test_a_run_failing_after_an_earlier_success_names_every_cause_to_look_for():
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
        runs_replaying(listing), NOTES_REPOSITORY, NOTES_BRANCH
    ).latest_success(DispatchWorkflow.location)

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

    assert dispatch.state is DispatchState.TOKEN_STORED_AFTER_FAILURE


def test_a_dispatch_that_never_ran_is_reported():
    dispatch = dispatch_of(DatasetLocation.WORKFLOW_RUNS_NONE, TOKEN_BEFORE_FAILURE)

    assert dispatch.state is DispatchState.NEVER_RAN


@pytest.mark.parametrize(
    ("listing", "expected"),
    [
        (DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, DispatchState.STARTS_BUILD),
        (
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
            DispatchState.RUN_FAILED,
        ),
    ],
)
def test_a_secret_that_cannot_be_read_leaves_the_verdict_to_the_runs(listing, expected):
    dispatch = dispatch_of(listing, refused(NOTES_REPOSITORY, HTTPStatus.FORBIDDEN))

    assert dispatch.state is expected


def test_a_failed_run_is_linked():
    """
    The latest failed run's page is linked.
    """
    listing = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED
    latest = RunListing.read(
        runs_replaying(listing), NOTES_REPOSITORY, NOTES_BRANCH
    ).latest(DispatchWorkflow.location)

    assert latest.web_url in dispatch_of(listing, TOKEN_BEFORE_FAILURE).describe()


def test_every_failed_run_is_counted():
    """
    Every failed run in the listing is counted.
    """
    listing = DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED
    recorded = RunListing.read(runs_replaying(listing), NOTES_REPOSITORY, NOTES_BRANCH)

    dispatch = dispatch_of(listing, TOKEN_BEFORE_FAILURE)

    assert dispatch.runs.count(CheckOutcome.FAILURE) == len(recorded.workflow_runs)


def test_a_failed_run_reports_the_dispatch_run_history():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.run_history in dispatch.describe()


def test_a_missing_token_says_how_to_store_it():
    description = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    ).describe()

    assert (
        f"gh secret set {PlanSiteSecret.TOKEN} --repo {NOTES_REPOSITORY.full_name}"
        in description
    )


def test_a_missing_token_reports_the_dispatch_run_history():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
        refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
    )

    assert dispatch.run_history in dispatch.describe()


def test_a_failed_run_says_whether_the_token_is_stored():
    dispatch = dispatch_of(
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED, TOKEN_BEFORE_FAILURE
    )

    assert dispatch.token.describe(NOTES_REPOSITORY) in dispatch.describe()


def reading_with_runs_refused(status: HTTPStatus) -> DispatchReading:
    """
    :param status: The status GitHub refuses the notes repository's runs with.
    :return: What reading its dispatch found.
    """
    refusing = SecretAnsweringClient(
        {
            RunListing.path(NOTES_REPOSITORY, NOTES_BRANCH): runs_refused(
                NOTES_REPOSITORY, status
            )
        }
    )
    return DispatchReading.read(refusing, refusing, NOTES_REPOSITORY, NOTES_BRANCH)


def test_runs_that_cannot_be_read_leave_the_dispatch_unverified():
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
        {
            RunListing.path(repository, NOTES_BRANCH): runs_refused(
                repository, HTTPStatus.FORBIDDEN
            )
        }
    )
    return DispatchReading.read(refusing, refusing, repository, NOTES_BRANCH)


def test_the_own_repository_starting_the_build_is_ok():
    check = DispatchCheck(starting_the_build(NOTES_REPOSITORY), [])

    assert check.result().status is CheckStatus.OK


def test_the_own_repository_missing_the_token_needs_setup():
    check = DispatchCheck(missing_the_token(NOTES_REPOSITORY), [])

    assert check.result().status is CheckStatus.NEEDS_SETUP


def test_the_own_repository_is_judged_whatever_the_others_are():
    check = DispatchCheck(
        starting_the_build(NOTES_REPOSITORY), [missing_the_token(OTHER_REPOSITORY)]
    )

    assert check.result().status is CheckStatus.OK


def test_the_verdict_names_only_the_own_repository():
    check = DispatchCheck(
        missing_the_token(NOTES_REPOSITORY), [missing_the_token(OTHER_REPOSITORY)]
    )

    detail = check.result().detail

    assert NOTES_REPOSITORY.full_name in detail
    assert OTHER_REPOSITORY.full_name not in detail


def test_a_token_waiting_for_the_next_push_is_not_verified():
    result = DispatchCheck(
        dispatch_of(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
            stored(DatasetLocation.PLAN_SITE_TOKEN_STORED_AFTER_FAILURE),
        ),
        [],
    ).result()

    assert result.status is CheckStatus.UNVERIFIED
    assert result.detail.startswith(UNVERIFIED_PREFIX)


def test_a_private_own_repository_is_pointed_at_the_local_site_instead():
    """
    The published site leaves a private repository's plans out, so its row informs
    rather than asks for a publication it would never show.
    """
    result = DispatchCheck(
        missing_the_token(NOTES_REPOSITORY),
        [],
        own_repository_visibility=RepositoryVisibility.PRIVATE,
    ).result()

    assert result.status is CheckStatus.INFORMATIONAL
    assert LocalSiteRecommendation.text in result.detail


def test_an_own_repository_of_unknown_visibility_is_judged_by_its_dispatch():
    """
    Without knowing it is private, the row asks for what the published site needs.
    """
    result = DispatchCheck(
        missing_the_token(NOTES_REPOSITORY),
        [],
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
        command=ProgramCall(sys.executable, ("-m", local_commands.__name__)),
        directory=tmp_path / "task",
        account=WindowsAccount("ada", "WORKSTATION"),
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
        starting_the_build(NOTES_REPOSITORY),
        [starting_the_build(OTHER_REPOSITORY)],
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
        own,
        [starting_the_build(OTHER_REPOSITORY)],
        private_other_repositories=[OTHER_REPOSITORY],
    )

    assert check.result() == CheckResult(CheckStatus.OK, own.describe())


def test_another_private_repository_recommends_nothing_once_the_local_site_is_installed(
    monkeypatch: pytest.MonkeyPatch, installed_local_site: LogonTaskService
):
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    own = starting_the_build(NOTES_REPOSITORY)
    check = DispatchCheck(
        own,
        [starting_the_build(OTHER_REPOSITORY)],
        private_other_repositories=[OTHER_REPOSITORY],
        installed_local_site=installed_local_site,
    )

    assert check.result() == CheckResult(CheckStatus.OK, own.describe())


def test_public_other_repositories_recommend_nothing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    own = starting_the_build(NOTES_REPOSITORY)
    check = DispatchCheck(own, [starting_the_build(OTHER_REPOSITORY)])

    assert check.result() == CheckResult(CheckStatus.OK, own.describe())


# %% every other repository is informational


def test_every_other_repository_has_one_informational_row():
    others = [
        starting_the_build(OTHER_REPOSITORY),
        missing_the_token(Repository.parse("an-owner/a-third-repository")),
    ]
    check = DispatchCheck(starting_the_build(NOTES_REPOSITORY), others)

    assert check.other_results() == [
        CheckResult(CheckStatus.INFORMATIONAL, other.describe()) for other in others
    ]


def test_another_repository_missing_the_token_stays_informational_and_says_so():
    check = DispatchCheck(
        starting_the_build(NOTES_REPOSITORY), [missing_the_token(OTHER_REPOSITORY)]
    )

    (row,) = check.other_results()

    assert row.status is CheckStatus.INFORMATIONAL
    assert row.detail == missing_the_token(OTHER_REPOSITORY).describe()


def test_another_repository_that_cannot_be_read_is_not_a_fault():
    check = DispatchCheck(
        starting_the_build(NOTES_REPOSITORY), [unreadable(OTHER_REPOSITORY)]
    )

    (row,) = check.other_results()

    assert row.status is CheckStatus.INFORMATIONAL
    assert row.detail == unreadable(OTHER_REPOSITORY).describe()
    assert check.result().status is CheckStatus.OK


def test_the_rows_are_the_verdict_then_one_per_other_repository():
    check = DispatchCheck(
        starting_the_build(NOTES_REPOSITORY),
        [missing_the_token(OTHER_REPOSITORY)],
    )

    assert check.rows() == [check.result(), *check.other_results()]


# %% the repositories the hub lists


@pytest.fixture
def notes_location() -> PersonalNotesLocation:
    """:return: Notes kept on the fork checkout's ``origin``."""
    return PersonalNotesLocation(
        RemoteName.ORIGIN,
        NOTES_BRANCH,
        (ProjectLocation.PERSONAL_NOTES_DOCUMENT).as_posix(),
    )


def notes_branch_of(
    fork_checkout: ForkCheckout, notes_location: PersonalNotesLocation
) -> RemoteBranch:
    """:return: The notes branch *notes_location* names, in the fork checkout."""
    return RemoteBranch(
        Remote(GitCommandRunner(fork_checkout.project_root), notes_location.remote),
        notes_location.branch,
    )


def test_without_a_hub_only_the_notes_repository_is_published(
    fork_checkout: ForkCheckout, notes_location: PersonalNotesLocation
):
    """
    A notes branch with no hub file publishes its own repository alone.
    """
    assert PlanHub.published_repositories(
        notes_branch_of(fork_checkout, notes_location), NOTES_REPOSITORY
    ) == [NOTES_REPOSITORY]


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
        Remote(GitCommandRunner(fork_checkout.project_root), RemoteName.ORIGIN),
        NOTES_BRANCH,
    ).write(
        {SiteProjectLocation.PLAN_HUB.as_posix(): own_copy.to_text()}, "List the hub"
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
        notes_branch_of(fork_checkout, notes_location),
        NOTES_REPOSITORY,
        str(tmp_path),
    ) == [NOTES_REPOSITORY, OTHER_REPOSITORY]


# %% reading the repositories at the same time


THIRD_REPOSITORY = Repository.parse("an-owner/a-third-repository")
"""
A third repository the plan site publishes.
"""

BARRIER_TIMEOUT_SECONDS = 10.0
"""
How long a read waits for the others before the test fails instead of hanging.
"""


@dataclass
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

    def attempt_get(self, path: str) -> GitHubResponse:
        if path in self.run_paths:
            self.barrier.wait(BARRIER_TIMEOUT_SECONDS)
        return GitHubResponse(
            None,
            failure=GitHubRequestFailed.for_status(
                status=HTTPStatus.NOT_FOUND,
                detail="",
                method=HttpMethod.GET,
                path=path,
                credential_origin=CredentialProvider.CALLER,
            ),
        )


@dataclass
class PathAnsweringClient(SecretAnsweringClient):
    """
    Answers each path with a recorded answer, and every other path the same way.
    """

    other_answer: GitHubResponse
    """
    The answer of a path with no recorded one.
    """

    def attempt_get(self, path: str) -> GitHubResponse:
        """
        :meth:`SecretAnsweringClient.attempt_get`, with :attr:`other_answer` for a path
        with no recorded answer.
        """
        return self.answers.get(path, self.other_answer)


@dataclass
class RaisingClient(GitHubAttemptReader):
    """
    Raises on every read instead of answering.
    """

    def attempt_get(self, path: str) -> GitHubResponse:
        raise NotesRepositoryUnresolvedError("origin")


def test_every_repository_is_read_at_the_same_time():
    """
    The dispatch runs of every published repository are asked for together, and the
    readings keep the order of the repositories.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY, THIRD_REPOSITORY]
    client = SimultaneousReadClient(
        threading.Barrier(len(repositories)),
        {RunListing.path(repository, NOTES_BRANCH) for repository in repositories},
    )

    check = DispatchCheck.read(
        client, NOTES_REPOSITORY, NOTES_BRANCH, repositories[1:], None, None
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
        HttpMethod.GET, RunListing.path(unanswered, NOTES_BRANCH), "timed out"
    )
    answered_path = RunListing.path(answering, NOTES_BRANCH)
    client = PathAnsweringClient(
        {
            answered_path: runs_replaying(
                DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, answering
            ).attempt_get(answered_path),
            TokenSecret.path(answering): TOKEN_BEFORE_FAILURE,
        },
        GitHubResponse(None, failure=timeout),
    )

    check = DispatchCheck.read(
        client, NOTES_REPOSITORY, NOTES_BRANCH, [OTHER_REPOSITORY], None, None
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
        unanswered: UnreadableDispatch(unanswered, timeout),
    }
    assert readings[unanswered].status is CheckStatus.UNVERIFIED


@dataclass(frozen=True)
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
        runs_path = RunListing.path(repository, NOTES_BRANCH)
        answers[runs_path] = runs_replaying(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED, repository
        ).attempt_get(runs_path)
        answers[TokenSecret.path(repository)] = TOKEN_BEFORE_FAILURE
        answers[repository.api_path] = stored(DatasetLocation.REPOSITORY_NOT_FORK)
    refusal = GitHubRequestFailed(
        status=HTTPStatus.FORBIDDEN,
        detail="refused",
        method=HttpMethod.GET,
        path="a/path",
        credential_origin=CredentialProvider.CALLER,
    )
    client = PathAnsweringClient(
        {path: answer for path, answer in answers.items() if path not in refused_paths},
        GitHubResponse(None, failure=refusal),
    )
    check = DispatchCheck.read(
        client, NOTES_REPOSITORY, NOTES_BRANCH, [OTHER_REPOSITORY], None, None
    )
    return OneRefusedRead(check, refusal)


def test_only_an_unread_visibility_is_said_beside_what_was_found():
    """
    Each repository's own row says it is not known to be private or public, and why.
    """
    repositories = [NOTES_REPOSITORY, OTHER_REPOSITORY]
    read = check_with_refused([repository.api_path for repository in repositories])

    reason = ReadRefusal(read.refusal).describe()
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
        [TokenSecret.path(repository) for repository in repositories]
    )

    unread = TokenSecret(SecretState.UNREADABLE, refusal=read.refusal)
    assert [row.detail for row in read.check.rows()] == [
        f"{starting_the_build(repository).describe()}; {unread.describe(repository)}"
        for repository in repositories
    ]
    assert read.check.result().status is CheckStatus.OK


def test_a_repository_whose_runs_cannot_be_read_gives_one_reason():
    """
    Where nothing of a repository could be read, its row names the unread runs alone.
    """
    read = check_with_refused(
        [RunListing.path(OTHER_REPOSITORY, NOTES_BRANCH), OTHER_REPOSITORY.api_path]
    )

    (row,) = read.check.other_results()

    assert row.detail == UnreadableDispatch(OTHER_REPOSITORY, read.refusal).describe()


def test_a_read_that_raises_is_raised_not_turned_into_a_pass():
    """
    A read that raises instead of answering ends the check with that error.
    """
    with pytest.raises(NotesRepositoryUnresolvedError):
        DispatchCheck.read(
            RaisingClient(),
            NOTES_REPOSITORY,
            NOTES_BRANCH,
            [OTHER_REPOSITORY],
            None,
            None,
        )


# %% the command


def test_a_notes_remote_off_github_cannot_be_checked(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(fork_checkout.project_root)
    monkeypatch.delenv(ClaudeCodeVariable.PROJECT_DIRECTORY, raising=False)

    with pytest.raises(NotesRepositoryUnresolvedError):
        dispatch_check.report_dispatch()


def test_runs_that_cannot_be_read_are_reported_as_not_verified():
    result = DispatchCheck(
        reading_with_runs_refused(HTTPStatus.UNAUTHORIZED), []
    ).result()

    assert result.status is CheckStatus.UNVERIFIED
    assert result.detail.startswith(UNVERIFIED_PREFIX)


def test_the_recorded_site_repository_is_named_in_the_command():
    """
    The publication command names the site repository the notes branch records.
    """
    site = SiteRepository(Repository("An-Owner", "a-site"))
    check = DispatchCheck(
        dispatch_of(
            DatasetLocation.PLAN_SITE_DISPATCH_RUNS_NEVER_SUCCEEDED,
            refused(NOTES_REPOSITORY, HTTPStatus.NOT_FOUND),
        ),
        [],
        site,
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
    failure = GitHubRequestFailed.for_status(
        status=HTTPStatus.FORBIDDEN,
        detail="first line\nsecond line",
        method=HttpMethod.GET,
        path=TokenSecret.path(NOTES_REPOSITORY),
        credential_origin=CredentialProvider.CALLER,
    )

    assert "\n" not in ReadRefusal(failure).describe()
