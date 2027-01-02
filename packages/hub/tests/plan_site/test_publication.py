"""
Tests for plan_site/publication.py: publishing a repository's plans on the user's plan
site, against bare repositories standing in for GitHub and recorded run listings.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import Enum, StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
import yaml

from basstler.git.base_and_head import BaseAndHead
import basstler.plan_site.publication

from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.markdown_code_block import CodeBlockLanguage
from basstler.bash import Bash, LocatedProgram
from basstler.directory_tree import DirectoryTree
from basstler.exit_codes import StackExitCode
from basstler.git.branch import Branch
from basstler.git.remote_branch import RemoteBranch
from basstler.environment import GitHubCredentialVariable
from basstler.git_option import GitOption
from basstler.git.commands import (
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
)
from basstler.github.remote import GitHubRemote
from basstler.github.actions_budget import ActionsBudget
from basstler.github.client import (
    GitHubReader,
    GitHubResponse,
    GitHubWrite,
    GitHubWriter,
    HttpMethod,
)
from basstler.github.credential import CredentialProvider, GitHubCommand
from basstler.github.exceptions import (
    GitHubCallFailed,
    GitHubCredentialRejected,
    GitHubRepositoryMoved,
    GitHubRequestFailed,
    GitHubUnreachableError,
)
from basstler.github.repository import (
    GitHubAddress,
    NewTokenPage,
    Repository,
)
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.rest_models import RestPullRequestSummary
from basstler.github.token_form import CreateToken, StoreToken, TokenStep
from basstler.github.run_listing import ListedRun, RunListing
from basstler.github.states import CheckOutcome
from basstler.github.workflows import Workflow
from basstler.github.release_version import PublishedReleases, ReleaseVersion
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.personal_notes.exceptions import (
    NotesRepositoryNotReachedError,
)
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan_site import (
    merge_workflow_removal,
    site_workflow_refresh,
    token_storage,
)
from basstler.plan_site.build_start import SiteAccess
from basstler.plan_site.exceptions import (
    MalformedHubEntryError,
    PublicationPushRefusedError,
    WriteAccessRefusal,
    PushRefusal,
    SiteRepositoryUnreachableError,
)
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.merge_workflow_removal import MergeWorkflowRemovalNotice
from basstler.plan_site.publication import (
    PUBLICATION_COMMAND,
    PlanSitePublication,
    PublicationOption,
    PublicationReport,
    publish,
)
from basstler.plan_site.publication import app as publication_app
from basstler.plan_site.site_read import (
    CredentialAccessFix,
    GitHubOutageFix,
    RefusalCorrectionFix,
    RepositoryAttachmentFix,
    SiteReadFix,
)
from basstler.plan_site.session_start_steps import (
    MergeWorkflowCleanup,
    SiteRepositoryChange,
    SiteWorkflowUpdate,
)
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.site_workflow_refresh import (
    SiteWorkflowRefresh,
    refresh_site_workflow,
)
from basstler.plan_site.user_steps import (
    MergeWorkflowRemovalPullRequest,
    PendingStep,
    PrivateRepositoryAccess,
    UserStep,
)
from basstler.plan_site.workflows import (
    BuildSecret,
    DispatchWorkflow,
    GitHubCommandLineOption,
    PlanSiteJob,
    PlanSiteSecret,
    DailyBuildWorkflow,
    SiteWorkflow,
    WorkflowFile,
    WorkflowStep,
)
from basstler.review_triage.viewed_request import ReviewTriageSecret
from basstler.github.cron_expression import CronExpression
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import (
    Deadline,
    NOT_CHECKED_PREFIX,
    SessionStart,
    SummaryRow,
)
from basstler.setup.steps import Host
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile
from basstler.upstream_reviews.action.branch import BasstlerSource

from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.replay import ReplayingRestClient

from basstler_testing.waiting import PATIENCE_SECONDS, wait_until

from .marked_deadline import DeadlineOnceMarked

BRANCH_OR_TAG = "v9.9.9"
"""
The basstler release the published workflows run.
"""

NETWORK_DOWN = "[Errno 101] Network is unreachable"
"""
What a call reports when the network is down.
"""

NOTES_BRANCH = PersonalNotesSetting.BRANCH.default
"""
The notes branch every repository under test keeps its notes on.
"""

# %% a notes repository, its site repository and other registered repositories


@dataclass(kw_only=True)
class PullRequestOpeningClient(ReplayingRestClient, GitHubWriter):
    """
    Answers reads from recordings, and every write with :attr:`opened`, or with
    :attr:`failure` when one is set, recording it.
    """

    opened: Any = None
    """
    The pull request every write answers with.
    """

    failure: GitHubCallFailed | None = None
    """
    Why every write fails, ``None`` when none does.
    """

    writes: list[GitHubWrite] = field(default_factory=list)
    """
    Every write sent, oldest first.
    """

    refusals: dict[str, GitHubCallFailed] = field(default_factory=dict)
    """
    Why each path that is refused is refused, by path.
    """

    refusal_waits: tuple[timedelta, ...] = ()
    """
    The waits every refused read reports it was asked again after.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        """
        Like :meth:`ReplayingRestClient.attempt_get`, but a path in :attr:`refusals` is
        answered with its refusal.
        """
        if path in self.refusals:
            self.calls.append(path)
            return GitHubResponse(
                body=None, failure=self.refusals[path], waits=self.refusal_waits
            )
        return super().attempt_get(path=path)

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        self.writes.append(write)
        if self.failure is not None:
            return GitHubResponse(body=None, failure=self.failure)
        return GitHubResponse(body=self.opened)


def refusal_of(
    path: str,
    status: HTTPStatus,
    detail: str = "",
    kind: type[GitHubRequestFailed] = GitHubRequestFailed,
) -> GitHubRequestFailed:
    """
    :param path: The API path GitHub refuses.
    :param status: The status it refuses it with.
    :param detail: The body the refusal comes with.
    :param kind: The refusal's type.
    :return: The refusal.
    """
    return kind(
        status=status,
        detail=detail,
        method=HttpMethod.GET,
        path=path,
        credential_origin=CredentialProvider.CALLER,
    )


def bare_repository(path: Path) -> Path:
    """
    :param path: Where to create it, ending ``<owner>/<name>.git``.
    :return: The new, empty bare repository.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            GitOption.BARE,
            GitOption.INITIAL_BRANCH.join_value(value="main"),
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


@dataclass(frozen=True, kw_only=True)
class Publishing:
    """
    A clone of a notes repository, with the bare repositories it publishes through kept
    under one root standing in for GitHub.
    """

    checkout: ForkCheckout
    """
    The clone, whose ``origin`` is the notes repository.
    """

    root: Path
    """
    The directory holding every bare repository as ``<owner>/<name>.git``.
    """

    @property
    def notes_repository(self) -> Repository:
        """:return: The repository the clone's ``origin`` points at."""
        return Repository.from_remote_url(
            url=self.git(
                GitSubcommand.REMOTE,
                RemoteAction.GET_URL,
                RemoteName.ORIGIN,
                directory=self.checkout.project_root,
            ).stdout.strip()
        )

    @property
    def site(self) -> SiteRepository:
        """:return: The site repository under the notes repository's owner."""
        return SiteRepository.default_for(notes_repository=self.notes_repository)

    def path_of(self, *, repository: Repository) -> Path:
        """:return: The bare repository standing in for *repository*."""
        return self.root / repository.owner / f"{repository.name}.git"

    def create(self, *, repository: Repository, branch: str | None = None) -> None:
        """
        Create *repository*, with one commit on *branch* when one is given.
        """
        path = bare_repository(self.path_of(repository=repository))
        if branch is None:
            return
        self.git(
            GitSubcommand.SYMBOLIC_REFERENCE,
            SymbolicReference.HEAD,
            f"{ReferenceNamespace.BRANCHES}/{branch}",
            directory=path,
        )
        GitCommandRunner(working_directory=self.checkout.project_root).run(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            path.as_uri(),
            f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{branch}",
        )

    def publication(
        self, *, runs: PullRequestOpeningClient, in_cloud_session: bool = False
    ) -> PlanSitePublication:
        """:return: Publishing the notes repository on its site."""
        return PlanSitePublication(
            git=GitCommandRunner(working_directory=self.checkout.project_root),
            notes_remote=RemoteName.ORIGIN,
            dispatch_workflow=DispatchWorkflow(
                notes_repository=self.notes_repository,
                notes_branch=NOTES_BRANCH,
                site=self.site,
            ),
            site_workflow=SiteWorkflow(
                branch_or_tag=BRANCH_OR_TAG, registry=self.notes_repository
            ),
            github=runs,
            remote_root=self.root.as_uri(),
            in_cloud_session=in_cloud_session,
        )

    @staticmethod
    def git(*arguments: str, directory: Path) -> subprocess.CompletedProcess[str]:
        """:return: The finished git command, run in *directory*."""
        return subprocess.run(
            [LocatedProgram.GIT, *arguments],
            cwd=directory,
            capture_output=True,
            encoding="utf-8",
        )

    def file(self, *, repository: Repository, branch: str, path: str) -> str | None:
        """:return: The file on *repository*'s *branch*, ``None`` when it has none."""
        shown = self.git(
            GitSubcommand.SHOW,
            f"{branch}:{path}",
            directory=self.path_of(repository=repository),
        )
        return shown.stdout.rstrip("\n") if shown.returncode == 0 else None

    def tip_on_notes(self, *, branch: str) -> GitCommit:
        """:return: The tip commit of *branch* on the notes repository."""
        return GitCommandRunner(working_directory=self.checkout.fork_path).commit_at(
            revision=UnresolvedRevision(
                expression=f"{ReferenceNamespace.BRANCHES}/{branch}"
            )
        )

    def parents_on_notes(self, *, branch: str) -> tuple[GitCommit, ...]:
        """:return: The parents of *branch*'s tip on the notes repository."""
        return GitCommandRunner(working_directory=self.checkout.fork_path).parents_of(
            revision=self.tip_on_notes(branch=branch)
        )

    def hub_on(self, *, repository: Repository) -> PlanHub | None:
        """:return: The hub file on *repository*'s notes branch."""
        return PlanHub.from_yaml(
            text=self.file(
                repository=repository,
                branch=NOTES_BRANCH,
                path=SiteProjectLocation.PLAN_HUB.as_posix(),
            )
        )

    def runs(
        self,
        *,
        site_listing: DatasetLocation,
        notes_listing: DatasetLocation,
        site_branch: str = PlanSitePublication.initial_branch,
        notes_details: DatasetLocation = DatasetLocation.REPOSITORY_NOT_FORK,
        open_pull_requests: tuple[DatasetLocation, ...] = (),
        closed_pull_requests: tuple[DatasetLocation, ...] = (),
        notes_default_branch: str = UPSTREAM_BASE,
    ) -> PullRequestOpeningClient:
        """:return: A client answering both run listings, the details of every
        repository under :attr:`root`, the notes repository's pull requests
        removing the merge workflow from recordings, a missing site repository as GitHub refuses it, and
        opening :attr:`DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST`."""
        removal = self.merge_workflow_removal_into(base=notes_default_branch)
        site_refusals = (
            {}
            if self.path_of(repository=self.site.repository).exists()
            else {
                self.site.repository.api_path: refusal_of(
                    self.site.repository.api_path, HTTPStatus.NOT_FOUND
                )
            }
        )
        return PullRequestOpeningClient(
            responses={
                **{
                    Repository(
                        owner=path.parent.name, name=path.stem
                    ).api_path: json.loads(
                        DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding="utf-8")
                    )
                    for path in self.root.glob("*/*.git")
                },
                RunListing.path(
                    branch=Branch(repository=self.site.repository, name=site_branch)
                ): json.loads(site_listing.read_text(encoding="utf-8")),
                RunListing.path(
                    branch=Branch(repository=self.notes_repository, name=NOTES_BRANCH)
                ): json.loads(notes_listing.read_text(encoding="utf-8")),
                self.notes_repository.api_path: json.loads(
                    notes_details.read_text(encoding="utf-8")
                ),
                removal.open_pull_requests_path: [
                    json.loads(listed.read_text(encoding="utf-8"))
                    for listed in open_pull_requests
                ],
                PullRequestListState.ALL.path_between(ends=removal): [
                    json.loads(TextFile(path=listed).read())
                    for listed in (*open_pull_requests, *closed_pull_requests)
                ],
            },
            opened=json.loads(
                DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST.read_text(encoding="utf-8")
            ),
            refusals=site_refusals,
        )

    def merge_workflow_removal_into(
        self, *, base: str
    ) -> MergeWorkflowRemovalPullRequest:
        """
        :param base: The notes repository's default branch.
        :return: The merge workflow's removal as proposed into *base*.
        """
        return MergeWorkflowRemovalPullRequest(
            branches=BaseAndHead(
                base=Branch(repository=self.notes_repository, name=base),
                head=Branch(
                    repository=self.notes_repository,
                    name=PlanSitePublication.merge_workflow_branch,
                ),
            )
        )

    @property
    def merge_workflow_removal(self) -> MergeWorkflowRemovalPullRequest:
        """:return: The merge workflow's removal as proposed into ``main``."""
        return self.merge_workflow_removal_into(base=UPSTREAM_BASE)

    def merge_the_removal(self) -> None:
        """
        Merge the branch removing the merge workflow into the notes repository's default
        branch, as merging its pull request does.
        """
        self.git(
            GitSubcommand.BRANCH,
            GitOption.FORCE,
            UPSTREAM_BASE,
            PlanSitePublication.merge_workflow_branch,
            directory=self.checkout.fork_path,
        )

    def fork_runs(self) -> PullRequestOpeningClient:
        """:return: A client answering both run listings with no runs, for a notes
        repository that is a fork."""
        return self.runs(
            site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
            notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
            notes_details=DatasetLocation.REPOSITORY_FORK,
        )

    def runs_none(self) -> PullRequestOpeningClient:
        """:return: A client answering both run listings with no runs."""
        return self.runs(
            site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
            notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        )


@pytest.fixture
def publishing(fork_checkout: ForkCheckout, tmp_path: Path) -> Publishing:
    """:return: A notes repository with no site repository yet."""
    return Publishing(checkout=fork_checkout, root=tmp_path)


@pytest.fixture(scope="session")
def published_original(
    fork_checkout_original: ForkCheckout, tmp_path_factory: pytest.TempPathFactory
) -> Publishing:
    """
    :return: What every :func:`published` is a copy of, only to copy and never to
        change.
    """
    directory = tmp_path_factory.mktemp("published-original")
    publishing = Publishing(
        checkout=fork_checkout_original.copy_into(parent_directory=directory),
        root=directory,
    )
    publishing.create(repository=publishing.site.repository)
    publishing.publication(runs=publishing.runs_none()).publish()
    return publishing


@dataclass(frozen=True, kw_only=True)
class UnansweredOnce(GitCommandRunner):
    """
    Runs git, but the next listing of a repository's branches gets no answer, as when
    the network fails for a moment.
    """

    unanswered: list[str]
    """
    The locations whose next listing fails, each taken out once it has.
    """

    def attempt(
        self,
        *arguments: str,
        environment: Mapping[str, str] | None = None,
        strip_output: bool = True,
    ) -> GitCommandResult:
        """
        :meth:`GitCommandRunner.attempt`, failing a listing named in :attr:`unanswered`.
        """
        location = next((name for name in self.unanswered if name in arguments), None)
        if location is None or GitOption.HEADS not in arguments:
            return super().attempt(
                *arguments, environment=environment, strip_output=strip_output
            )
        self.unanswered.remove(location)
        return GitCommandResult(
            arguments=arguments, exit_status=128, output="", error_output=NETWORK_DOWN
        )


@pytest.fixture
def published(published_original: Publishing, tmp_path: Path) -> Publishing:
    """:return: A notes repository published once on an empty site repository."""
    return Publishing(
        checkout=published_original.checkout.copy_into(parent_directory=tmp_path),
        root=tmp_path,
    )


# %% the site repository


def test_a_missing_site_repository_is_left_to_the_user_and_nothing_is_written(
    publishing,
):
    """A missing site repository is left to the user and nothing is written."""
    report = publishing.publication(runs=publishing.runs_none()).publish()

    assert [pending.step for pending in report.pending] == [
        UserStep.CREATE_SITE_REPOSITORY
    ]
    assert report.written == []


def test_a_missing_site_repository_is_reported_with_the_private_notes_read_access(
    publishing,
):
    """
    The read access a private notes repository needs is reported before the user
    creates the site repository, not only once it exists.
    """
    runs = private_runs(publishing, secret_refused(publishing, HTTPStatus.NOT_FOUND))

    report = publishing.publication(runs=runs).publish()

    assert [pending.step for pending in report.pending] == [
        UserStep.CREATE_SITE_REPOSITORY,
        UserStep.GIVE_BUILD_READ_ACCESS,
    ]
    assert report.written == []


def test_creating_the_site_repository_warns_what_the_public_site_shows_of_private_notes(
    publishing,
):
    """
    The site repository is created public, so the warning that the site shows the
    private notes is read before it is created.
    """
    runs = private_runs(publishing, secret_refused(publishing, HTTPStatus.NOT_FOUND))

    report = publishing.publication(runs=runs).publish()

    assert (
        pending_step(report, UserStep.CREATE_SITE_REPOSITORY).warning
        == PrivateRepositoryAccess(
            site=publishing.site, private_repositories=(publishing.notes_repository,)
        ).pending.warning
    )


def site_refused(publishing: Publishing) -> PullRequestOpeningClient:
    """
    :param publishing: A notes repository whose site repository git cannot reach.
    :return: A client that refuses reading the site repository, as GitHub does for one
        not attached to a cloud session.
    """
    runs = publishing.runs_none()
    path = publishing.site.repository.api_path
    runs.refusals[path] = refusal_of(path, HTTPStatus.FORBIDDEN)
    return runs


def test_a_refused_site_repository_is_not_left_to_the_user_to_create(publishing):
    """
    A site repository GitHub refuses to show may exist, so publication stops instead
    of asking for it to be created.
    """
    with pytest.raises(SiteRepositoryUnreachableError):
        publishing.publication(runs=site_refused(publishing)).publish()


def test_a_refused_site_repository_is_reported_with_github_s_refusal(publishing):
    """
    The refusal that left the site repository unread is the one the error carries.
    """
    runs = site_refused(publishing)

    with pytest.raises(SiteRepositoryUnreachableError) as raised:
        publishing.publication(runs=runs).publish()

    assert raised.value.refusal == runs.refusals[publishing.site.repository.api_path]


def test_a_refused_site_repository_ends_the_command_with_its_exit_status(publishing):
    """
    The command ends with the status of the error that stopped it.
    """
    exit_status = publishing.publication(runs=site_refused(publishing)).run()

    assert exit_status == SiteRepositoryUnreachableError.exit_code


# %% why the site repository could not be read


def publication_access(publishing: Publishing) -> SiteAccess:
    """
    :param publishing: A notes repository and its site repository.
    :return: How publication reaches the site repository, and what it runs then.
    """
    return SiteAccess(
        site=publishing.site,
        retry_command=PUBLICATION_COMMAND,
        attachment_benefit=PlanSitePublication.site_attachment_benefit,
    )


@dataclass(frozen=True, kw_only=True)
class FailedSiteRead:
    """
    A failed read of the site repository, as publication met it.
    """

    refusal: GitHubCallFailed
    """
    Why GitHub's answer, or the lack of one, failed the read.
    """

    access: SiteAccess
    """
    Publication's access to the site repository, and what it runs then.
    """

    in_cloud_session: bool
    """
    Whether publication runs in a Claude Code cloud session.
    """


@dataclass(frozen=True, kw_only=True)
class SiteReadAttempt:
    """
    One way reading the site repository fails, and the fix publication should give.
    """

    refusal_for: Callable[[str], GitHubCallFailed]
    """
    Builds the failure for the site repository's API path.
    """

    fix_for: Callable[[FailedSiteRead], SiteReadFix]
    """
    Builds the fix publication should give for the failed read.
    """


class SiteReadCase(Enum):
    """
    Each way reading the site repository fails.
    """

    SESSION_PROXY = SiteReadAttempt(
        refusal_for=lambda path: refusal_of(
            path,
            HTTPStatus.FORBIDDEN,
            DatasetLocation.SESSION_PROXY_REFUSAL.read_text(encoding="utf-8"),
        ),
        fix_for=lambda read: RepositoryAttachmentFix(access=read.access),
    )
    """
    The cloud session's proxy refuses it in GitHub's place.
    """

    GITHUB_FORBIDS = SiteReadAttempt(
        refusal_for=lambda path: refusal_of(path, HTTPStatus.FORBIDDEN),
        fix_for=lambda read: CredentialAccessFix(
            access=read.access, in_cloud_session=read.in_cloud_session
        ),
    )
    """
    GitHub itself refuses the credential.
    """

    SERVER_ERROR = SiteReadAttempt(
        refusal_for=lambda path: refusal_of(path, HTTPStatus.BAD_GATEWAY),
        fix_for=lambda read: GitHubOutageFix(
            waits=(), retry_command=PUBLICATION_COMMAND
        ),
    )
    """
    GitHub answers with a server error.
    """

    NO_ANSWER = SiteReadAttempt(
        refusal_for=lambda path: GitHubUnreachableError(
            method=HttpMethod.GET, path=path, reason="timed out"
        ),
        fix_for=lambda read: GitHubOutageFix(
            waits=(), retry_command=PUBLICATION_COMMAND
        ),
    )
    """
    GitHub does not answer.
    """

    CREDENTIAL_REJECTED = SiteReadAttempt(
        refusal_for=lambda path: refusal_of(
            path, HTTPStatus.UNAUTHORIZED, kind=GitHubCredentialRejected
        ),
        fix_for=lambda read: RefusalCorrectionFix(
            refusal=read.refusal, retry_command=PUBLICATION_COMMAND
        ),
    )
    """
    GitHub rejects the token as invalid or expired.
    """

    REPOSITORY_MOVED = SiteReadAttempt(
        refusal_for=lambda path: refusal_of(
            path, HTTPStatus.MOVED_PERMANENTLY, kind=GitHubRepositoryMoved
        ),
        fix_for=lambda read: RefusalCorrectionFix(
            refusal=read.refusal, retry_command=PUBLICATION_COMMAND
        ),
    )
    """
    GitHub redirects to the repository's new name.
    """


@pytest.mark.parametrize("case", SiteReadCase)
@pytest.mark.parametrize("in_cloud_session", [True, False])
def test_each_failed_read_of_the_site_repository_gets_the_fix_for_its_cause(
    publishing, case, in_cloud_session
):
    """
    The proxy's own refusal, GitHub's refusal of the credential, GitHub being
    unavailable and a refusal that names its own fix each get their own fix.
    """
    runs = publishing.runs_none()
    path = publishing.site.repository.api_path
    runs.refusals[path] = case.value.refusal_for(path)

    with pytest.raises(SiteRepositoryUnreachableError) as raised:
        publishing.publication(runs=runs, in_cloud_session=in_cloud_session).publish()

    assert raised.value.fix == case.value.fix_for(
        FailedSiteRead(
            refusal=runs.refusals[path],
            access=publication_access(publishing),
            in_cloud_session=in_cloud_session,
        )
    )


def test_an_unavailable_github_is_fixed_with_the_waits_already_made(publishing):
    """
    The fix for an unavailable GitHub carries how long it was already waited for.
    """
    runs = publishing.runs_none()
    path = publishing.site.repository.api_path
    runs.refusals[path] = refusal_of(path, HTTPStatus.BAD_GATEWAY)
    runs.refusal_waits = tuple(PlanSitePublication.github_retry_policy.delays())

    with pytest.raises(SiteRepositoryUnreachableError) as raised:
        publishing.publication(runs=runs).publish()

    assert raised.value.fix == GitHubOutageFix(
        waits=runs.refusal_waits, retry_command=PUBLICATION_COMMAND
    )


def test_a_site_repository_git_cannot_reach_is_not_left_to_the_user_to_create(
    publishing,
):
    """
    GitHub shows the site repository, but git cannot fetch from it: git's failure is
    reported instead of asking for the repository to be created.
    """
    runs = publishing.runs_none()
    path = publishing.site.repository.api_path
    del runs.refusals[path]
    runs.responses[path] = json.loads(
        DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding="utf-8")
    )

    with pytest.raises(GitCommandFailed):
        publishing.publication(runs=runs).publish()


def test_an_empty_site_repository_gets_the_workflow_naming_the_notes_repository(
    published,
):
    """
    The site workflow goes on the initial branch of a site repository that has none.
    """
    assert (
        published.file(
            repository=published.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == SiteWorkflow(
            branch_or_tag=BRANCH_OR_TAG, registry=published.notes_repository
        ).text
    )


def test_the_workflow_goes_on_the_site_repository_s_default_branch(publishing):
    """The workflow goes on the site repository s default branch."""
    publishing.create(repository=publishing.site.repository, branch="trunk")
    runs = publishing.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        site_branch="trunk",
    )

    publishing.publication(runs=runs).publish()

    assert (
        publishing.file(
            repository=publishing.site.repository,
            branch="trunk",
            path=SiteWorkflow.location.as_posix(),
        )
        == SiteWorkflow(
            branch_or_tag=BRANCH_OR_TAG, registry=publishing.notes_repository
        ).text
    )


def test_the_site_workflow_calls_basstler_s_build_at_its_branch_or_tag():
    """
    The site workflow's build job calls basstler's build at the source it names.
    """
    workflow = SiteWorkflow(
        branch_or_tag=BRANCH_OR_TAG,
        registry=Repository(owner="an-owner", name="a-registry"),
    )

    job = WorkflowFile.from_yaml(workflow_text=workflow.text).jobs[PlanSiteJob.BUILD]

    assert job.called_workflow == (
        f"{BasstlerSource.REPOSITORY}/{SiteWorkflowLocation.PLAN_SITE_BUILD.as_posix()}"
        f"@{BRANCH_OR_TAG}"
    )


def test_a_written_site_workflow_reads_back_as_the_same_workflow():
    """
    A site workflow's text parses back into an equal workflow.
    """
    workflow = SiteWorkflow(
        branch_or_tag=BRANCH_OR_TAG,
        registry=Repository(owner="an-owner", name="a-registry"),
    )

    assert SiteWorkflow.from_yaml(workflow_text=workflow.text) == workflow


@pytest.mark.parametrize(
    ("repository", "expected"),
    [
        (
            Repository(owner="An-Owner", name="plans"),
            "https://an-owner.github.io/plans/",
        ),
        (
            Repository(owner="An-Owner", name="an-owner.github.io"),
            "https://an-owner.github.io/",
        ),
    ],
)
def test_the_site_is_served_from_the_repository_s_pages_address(repository, expected):
    """The site is served from the repository s pages address."""
    assert SiteRepository(repository=repository).site_url == expected


@pytest.mark.parametrize(
    "repository",
    [
        Repository(owner="an-owner", name="plans"),
        Repository(owner="an-owner", name="an-owner.github.io"),
    ],
)
def test_a_site_address_reads_back_as_the_repository_serving_it(repository):
    """A site address reads back as the repository serving it."""
    site = SiteRepository(repository=repository)

    assert SiteRepository.from_site_url(site_url=site.site_url) == site


def test_an_address_off_github_pages_names_no_site_repository():
    """An address off github pages names no site repository."""
    assert SiteRepository.from_site_url(site_url="https://plans.example.com/") is None


def test_a_written_dispatch_workflow_reads_back_its_site_repository():
    """
    A written dispatch workflow names the site repository it was written for.
    """
    workflow = a_dispatch_workflow()

    assert (
        SiteRepository.from_dispatch_workflow(workflow_text=workflow.text)
        == workflow.site
    )


# %% the site the notes branch records


def notes_branch_of(fork_checkout: ForkCheckout) -> RemoteBranch[GitHubRemote]:
    """
    :param fork_checkout: The fork checkout.
    :return: Its notes branch on ``origin``.
    """
    return RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=fork_checkout.project_root),
            location=RemoteName.ORIGIN,
        ),
        name=NOTES_BRANCH,
    )


def test_a_notes_branch_recording_no_site_names_none(fork_checkout):
    """
    A notes branch with neither a dispatch workflow nor a hub file records no site.
    """
    assert (
        SiteRepository.recorded_on(notes_branch=notes_branch_of(fork_checkout)) is None
    )


def test_the_site_the_dispatch_workflow_starts_is_the_recorded_one(fork_checkout):
    """
    The dispatch workflow's site repository is the one the notes branch records.
    """
    workflow = DispatchWorkflow(
        notes_repository=Repository(owner="an-owner", name="a-project"),
        notes_branch=NOTES_BRANCH,
        site=SiteRepository(repository=Repository(owner="An-Owner", name="a-board")),
    )
    notes_branch = notes_branch_of(fork_checkout)
    notes_branch.write(
        files={workflow.location.as_posix(): workflow.text},
        message="Add the dispatch workflow",
    )

    assert SiteRepository.recorded_on(notes_branch=notes_branch) == workflow.site


def test_without_a_dispatch_workflow_the_hub_s_site_is_the_recorded_one(
    fork_checkout,
):
    """
    Without a dispatch workflow, the site the hub file names is the recorded one.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="a-board"))
    hub = PlanHub(registry="an-owner/a-project", site_url=site.site_url)
    notes_branch = notes_branch_of(fork_checkout)
    notes_branch.write(
        files={SiteProjectLocation.PLAN_HUB.as_posix(): hub.to_text()}, message="List"
    )

    assert SiteRepository.recorded_on(notes_branch=notes_branch) == site


@pytest.fixture
def clone_on_github(
    fork_checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Publishing:
    """
    :return: A clone whose ``origin`` is a repository on GitHub with a notes branch, and
        the session's project, with an empty site repository.
    """
    publishing = Publishing(checkout=fork_checkout, root=tmp_path / Host.GITHUB)
    project = Repository(owner="an-owner", name="a-project")
    publishing.create(repository=project, branch=NOTES_BRANCH)
    fork_checkout.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        publishing.path_of(repository=project).as_uri(),
    )
    publishing.create(repository=publishing.site.repository)
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION,
        ScratchRepository.url_rewriting_key(replacement=f"{publishing.root.as_uri()}/"),
        f"https://{Host.GITHUB}/",
    )
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY, fork_checkout.project_root.as_posix()
    )
    monkeypatch.setattr(
        basstler.plan_site.publication,
        "GitHubRestClient",
        lambda **keywords: publishing.runs_none(),
    )
    return publishing


def test_publishing_uses_the_site_the_notes_record(clone_on_github, monkeypatch):
    """
    The site need not be named again.
    """
    recorded = SiteRepository(repository=Repository(owner="an-owner", name="another"))
    notes_branch_of(clone_on_github.checkout).write(
        files={
            SiteProjectLocation.PLAN_HUB.as_posix(): PlanHub(
                registry=clone_on_github.notes_repository.full_name,
                site_url=recorded.site_url,
            ).to_text()
        },
        message="Record a site",
    )
    run = Mock(return_value=StackExitCode.SUCCESS)
    monkeypatch.setattr(
        PlanSitePublication, "run", lambda publication: run(publication)
    )

    publish()

    (publication,) = run.call_args.args
    assert publication.dispatch_workflow.site == recorded


def test_publishing_says_when_the_notes_cannot_be_read(clone_on_github, capsys):
    """
    Notes that cannot be read may record a site, so the default one is not taken.
    """
    DirectoryTree(
        root=clone_on_github.path_of(repository=clone_on_github.notes_repository)
    ).remove()

    status = publish()

    refusal = NotesRepositoryNotReachedError(remote=RemoteName.ORIGIN)
    assert (status, capsys.readouterr().err) == (
        StackExitCode.GITHUB_REQUEST_FAILED,
        f"{refusal}\n",
    )


def test_publishing_goes_only_to_the_notes_repository_that_is_named(clone_on_github):
    """
    Publishing goes only to the notes repository that is named.
    """
    notes_branch = notes_branch_of(clone_on_github.checkout)
    tip = notes_branch.write(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix(): TextFile(
                path=DatasetLocation.NOTES_REPOSITORY_POINTER
            ).read()
        },
        message="Name the notes repository",
    )

    status = publish()

    assert (status, notes_branch.read_tip()) == (
        StackExitCode.GITHUB_REQUEST_FAILED,
        tip,
    )


# %% the hub file


def test_the_notes_repository_is_listed_in_its_own_hub_with_the_site_address(
    published,
):
    """The notes repository is listed in its own hub with the site address."""
    assert published.hub_on(repository=published.notes_repository) == PlanHub(
        registry=published.notes_repository.full_name,
        repositories=[published.notes_repository.full_name],
        site_url=published.site.site_url,
    )


def test_a_second_repository_is_listed_in_the_registry_named_by_the_site_workflow(
    published, tmp_path
):
    """A second repository is listed in the registry named by the site workflow."""
    second = ForkCheckout.create(parent_directory=tmp_path / "second")
    second_repository = Repository(
        owner=published.notes_repository.owner, name="another"
    )
    published.create(repository=second_repository)
    second.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        published.path_of(repository=second_repository).as_uri(),
    )
    second_publishing = Publishing(checkout=second, root=published.root)

    second_publishing.publication(runs=second_publishing.runs_none()).publish()

    expected = PlanHub(
        registry=published.notes_repository.full_name,
        repositories=[
            published.notes_repository.full_name,
            second_repository.full_name,
        ],
        site_url=published.site.site_url,
    )
    assert published.hub_on(repository=published.notes_repository) == expected
    assert published.hub_on(repository=second_repository) == expected


def test_a_hub_file_that_could_not_be_read_is_not_written_anew(published):
    """
    A registry that gives no answer may list other repositories, which a new hub file
    would take off the site.
    """
    publication = published.publication(runs=published.runs_none())
    notes_branch = publication.notes_branch_of(repository=published.notes_repository)
    path = SiteProjectLocation.PLAN_HUB
    hub = PlanHub.from_yaml(text=notes_branch.read_latest(path=path))
    hub.register(repository="an-owner/another")
    notes_branch.write(files={path.as_posix(): hub.to_text()}, message="List another")
    interrupted = replace(
        publication,
        git=UnansweredOnce(
            working_directory=publication.git.working_directory,
            unanswered=[notes_branch.repository.location],
        ),
    )

    with pytest.raises(GitCommandFailed):
        interrupted.register(
            registry=published.notes_repository,
            report=PublicationReport(site_url=published.site.site_url),
        )

    assert published.hub_on(repository=published.notes_repository) == hub


def test_a_site_workflow_that_could_not_be_read_keeps_its_registry(published):
    """
    A site that gives no answer may already have a registry, which publishing another
    repository must not replace.
    """
    publication = published.publication(runs=published.runs_none())
    another = replace(
        publication,
        site_workflow=replace(
            publication.site_workflow, registry=published.site.repository
        ),
    )
    site_branch = another.site_branch()
    before = site_branch.read_latest(path=SiteWorkflow.location)
    interrupted = replace(
        another,
        git=UnansweredOnce(
            working_directory=another.git.working_directory,
            unanswered=[site_branch.repository.location],
        ),
    )

    with pytest.raises(GitCommandFailed):
        interrupted.publish()

    assert site_branch.read_latest(path=SiteWorkflow.location) == before


def test_an_entry_that_names_no_repository_ends_publishing_with_nothing_written(
    published,
):
    """
    Which repositories the build must read is not known until the entry is corrected.
    """
    hub = published.hub_on(repository=published.notes_repository)
    with_an_entry_to_correct = replace(hub, repositories=[*hub.repositories, "oops"])
    notes_branch_of(published.checkout).write(
        files={
            SiteProjectLocation.PLAN_HUB.as_posix(): with_an_entry_to_correct.to_text()
        },
        message="List a repository by hand",
    )

    with pytest.raises(MalformedHubEntryError):
        published.publication(runs=published.runs_none()).publish()

    assert (
        published.hub_on(repository=published.notes_repository)
        == with_an_entry_to_correct
    )


# %% the dispatch workflow


def test_the_notes_branch_gets_the_dispatch_workflow(published):
    """
    The notes branch carries the dispatch workflow written for it.
    """
    assert published.file(
        repository=published.notes_repository,
        branch=NOTES_BRANCH,
        path=DispatchWorkflow.location.as_posix(),
    ) == (
        DispatchWorkflow(
            notes_repository=published.notes_repository,
            notes_branch=NOTES_BRANCH,
            site=published.site,
        ).text
    )


def test_the_dispatch_workflow_runs_on_every_push_to_the_notes_branch():
    """
    The dispatch workflow is triggered by pushes to the notes branch alone.
    """
    workflow = DispatchWorkflow(
        notes_repository=Repository(owner="an-owner", name="a-project"),
        notes_branch=NOTES_BRANCH,
        site=SiteRepository(repository=Repository(owner="an-owner", name="plans")),
    )

    assert WorkflowFile.from_yaml(workflow_text=workflow.text).pushed_branches == [
        NOTES_BRANCH
    ]


def test_the_dispatch_workflow_runs_only_in_the_notes_repository():
    """
    The dispatch job is limited to the notes repository, so forks never run it.
    """
    notes_repository = Repository(owner="an-owner", name="a-project")
    workflow = DispatchWorkflow(
        notes_repository=notes_repository,
        notes_branch=NOTES_BRANCH,
        site=SiteRepository(repository=Repository(owner="an-owner", name="plans")),
    )

    job = WorkflowFile.from_yaml(workflow_text=workflow.text).jobs[PlanSiteJob.DISPATCH]

    assert job.condition == f"github.repository == '{notes_repository.full_name}'"


def dispatch_step_of(workflow: DispatchWorkflow) -> WorkflowStep:
    """:return: The one step of *workflow*'s job."""
    (step,) = (
        WorkflowFile.from_yaml(workflow_text=workflow.text)
        .jobs[PlanSiteJob.DISPATCH]
        .steps
    )
    return step


def test_the_dispatch_workflow_starts_the_site_workflow_with_the_token():
    """The dispatch workflow starts the site workflow with the token."""
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    workflow = DispatchWorkflow(
        notes_repository=Repository(owner="an-owner", name="a-project"),
        notes_branch=NOTES_BRANCH,
        site=site,
    )

    step = dispatch_step_of(workflow)

    assert step.environment == {
        GitHubCredentialVariable.GH_TOKEN: f"${{{{ secrets.{PlanSiteSecret.TOKEN} }}}}"
    }
    assert step.command.splitlines()[-1] == (
        f"gh workflow run {SiteWorkflow.location.name} "
        f"--repo {site.repository.full_name}"
    )


def test_a_dispatch_without_the_stored_token_fails_with_an_error_saying_how_to_store_it():
    """
    A missing secret leaves the token empty, which used to fail inside ``gh`` without
    naming the secret.
    """
    workflow = a_dispatch_workflow()
    step = dispatch_step_of(workflow)

    finished = subprocess.run(
        Bash.locate(environment=os.environ).command("-c", step.command),
        env={GitHubCredentialVariable.GH_TOKEN: ""},
        capture_output=True,
        encoding="utf-8",
    )

    assert finished.returncode == 1
    assert finished.stdout.startswith(f"::error title={PlanSiteSecret.TOKEN} ")
    assert workflow.site.token_form_url() in finished.stdout
    assert f"{workflow.notes_repository.url}/settings/secrets/actions/new" in (
        finished.stdout
    )


# %% the merge workflow, which publishing no longer writes


def a_dispatch_workflow() -> DispatchWorkflow:
    """:return: A dispatch workflow from a notes repository to its site."""
    return DispatchWorkflow(
        notes_repository=Repository(owner="an-owner", name="a-project"),
        notes_branch=NOTES_BRANCH,
        site=SiteRepository(repository=Repository(owner="an-owner", name="plans")),
    )


def test_publishing_writes_no_merge_workflow(published):
    """
    Plan pages read every pull request's state live, and every push to the notes branch
    rebuilds the site, so no workflow starts the build on a pull request.
    """
    location = SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix()

    assert [
        published.file(
            repository=published.notes_repository, branch=branch, path=location
        )
        for branch in (UPSTREAM_BASE, PlanSitePublication.merge_workflow_branch)
    ] == [None, None]


def test_the_dispatch_workflow_keeps_to_the_actions_budget(tmp_path):
    """The dispatch workflow keeps to the actions budget."""
    workflow = a_dispatch_workflow()
    path = tmp_path / workflow.location.name
    path.write_text(workflow.text, encoding="utf-8")

    assert ActionsBudget().violations_of(workflow=Workflow.at(path=path)) == ()


# %% removing a merge workflow an earlier release installed


def install_merge_workflow(publishing: Publishing) -> Publishing:
    """:return: *publishing*, whose notes repository's default branch now holds the
    merge workflow as an earlier release wrote it."""
    RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=publishing.checkout.project_root),
            location=RemoteName.ORIGIN,
        ),
        name=UPSTREAM_BASE,
    ).write(
        files={
            SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix(): (
                DatasetLocation.FORMER_MERGE_WORKFLOW.read_text(
                    encoding="utf-8"
                ).rstrip("\n")
            )
        },
        message="Start the plan site build on every merge",
    )
    return publishing


@pytest.fixture
def installed_merge_workflow(published: Publishing) -> Publishing:
    """:return: A published notes repository whose default branch holds the merge
    workflow an earlier release wrote."""
    return install_merge_workflow(published)


def test_an_installed_merge_workflow_is_proposed_for_removal_in_a_pull_request(
    installed_merge_workflow,
):
    """An installed merge workflow is proposed for removal in a pull request."""
    client = installed_merge_workflow.runs_none()
    publication = installed_merge_workflow.publication(runs=client)

    publication.remove_merge_workflow()

    assert client.writes == [installed_merge_workflow.merge_workflow_removal.opening]
    assert (
        installed_merge_workflow.file(
            repository=installed_merge_workflow.notes_repository,
            branch=publication.merge_workflow_branch,
            path=SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix(),
        )
        is None
    )


def test_the_removal_s_branch_starts_from_the_default_branch_s_tip(
    installed_merge_workflow,
):
    """
    GitHub opens no pull request between branches with no history in common.
    """
    installed_merge_workflow.publication(
        runs=installed_merge_workflow.runs_none()
    ).remove_merge_workflow()

    assert installed_merge_workflow.parents_on_notes(
        branch=PlanSitePublication.merge_workflow_branch
    ) == (installed_merge_workflow.tip_on_notes(branch=UPSTREAM_BASE),)


def test_a_removal_branch_without_the_default_branch_s_history_is_rebuilt_on_it(
    installed_merge_workflow,
):
    """
    An earlier release wrote the merge workflow's branch with no parent.
    """
    publication = installed_merge_workflow.publication(
        runs=installed_merge_workflow.runs_none()
    )
    RemoteBranch(
        repository=GitHubRemote(git=publication.git, location=RemoteName.ORIGIN),
        name=publication.merge_workflow_branch,
    ).write(
        files={
            SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix(): (
                DatasetLocation.FORMER_MERGE_WORKFLOW.read_text(encoding="utf-8")
            )
        },
        message="Start the plan site build on every merge",
    )

    publication.remove_merge_workflow()

    assert installed_merge_workflow.parents_on_notes(
        branch=publication.merge_workflow_branch
    ) == (installed_merge_workflow.tip_on_notes(branch=UPSTREAM_BASE),)


def test_removing_the_merge_workflow_leaves_merging_its_pull_request_to_the_user(
    installed_merge_workflow,
):
    """Removing the merge workflow leaves merging its pull request to the user."""
    pull_request = RestPullRequestSummary.from_json(
        data=json.loads(
            DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST.read_text(encoding="utf-8")
        )
    )

    step = installed_merge_workflow.publication(
        runs=installed_merge_workflow.runs_none()
    ).remove_merge_workflow()

    assert step == MergeWorkflowRemovalPullRequest.merging(pull_request=pull_request)


def test_an_open_removal_pull_request_is_not_opened_again(installed_merge_workflow):
    """An open removal pull request is not opened again."""
    client = installed_merge_workflow.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        open_pull_requests=(DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST,),
    )

    installed_merge_workflow.publication(runs=client).remove_merge_workflow()

    assert client.writes == []


@pytest.mark.parametrize("branch_kept", [True, False], ids=["kept", "deleted"])
def test_a_removal_closed_without_merging_is_not_proposed_again(
    installed_merge_workflow, branch_kept: bool
):
    """
    Closing it is the user's no, whether or not its branch is still there.
    """
    publishing = installed_merge_workflow
    branch = PlanSitePublication.merge_workflow_branch
    if branch_kept:
        publishing.publication(runs=publishing.runs_none()).remove_merge_workflow()
    notes = publishing.checkout.fork_path
    before = publishing.git(GitSubcommand.FOR_EACH_REFERENCE, directory=notes).stdout
    client = publishing.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        closed_pull_requests=(DatasetLocation.MERGE_WORKFLOW_REMOVAL_CLOSED,),
    )

    step = publishing.publication(runs=client).remove_merge_workflow()

    assert (step, client.writes) == (None, [])
    assert (
        publishing.git(GitSubcommand.FOR_EACH_REFERENCE, directory=notes).stdout
        == before
    )
    assert (branch in before) is branch_kept


@pytest.mark.parametrize(
    ("open_pull_requests", "closed_pull_requests"),
    [
        (
            (DatasetLocation.MERGE_WORKFLOW_PULL_REQUEST,),
            (DatasetLocation.MERGE_WORKFLOW_REMOVAL_CLOSED,),
        ),
        ((), (DatasetLocation.MERGE_WORKFLOW_REMOVAL_MERGED,)),
        ((), (DatasetLocation.MERGE_WORKFLOW_INSTALLATION_CLOSED,)),
    ],
    ids=["proposed-again-by-hand", "merged", "installation-closed"],
)
def test_a_closed_pull_request_that_declines_no_removal_leaves_the_proposal(
    installed_merge_workflow,
    open_pull_requests: tuple[DatasetLocation, ...],
    closed_pull_requests: tuple[DatasetLocation, ...],
):
    """
    Only the last removal proposed can say no: rebuilding the branch of an earlier
    release's pull request, which added the workflow, closes that one.
    """
    client = installed_merge_workflow.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        open_pull_requests=open_pull_requests,
        closed_pull_requests=closed_pull_requests,
    )

    step = installed_merge_workflow.publication(runs=client).remove_merge_workflow()

    assert step.step is UserStep.REMOVE_MERGE_WORKFLOW


def test_a_removal_another_session_just_pushed_is_not_deleted(
    installed_merge_workflow, monkeypatch
):
    """
    Two sessions that start with the same stale branch both mean to rebuild it, and
    deleting the first one's would close its pull request.
    """
    publishing = installed_merge_workflow
    slow = publishing.publication(runs=publishing.runs_none())
    branch = slow.merge_workflow_branch
    publishing.git(
        GitSubcommand.BRANCH,
        branch,
        UPSTREAM_BASE,
        directory=publishing.checkout.fork_path,
    )
    propose = slow.prepare_merge_workflow_removal()
    share_history = GitCommandRunner.share_history

    def share_history_once_the_other_pushed(git: GitCommandRunner, **commits) -> bool:
        """
        :meth:`GitCommandRunner.share_history`, during which the other session rebuilds
        the branch the slow one has read.
        """
        monkeypatch.setattr(GitCommandRunner, "share_history", share_history)
        publishing.publication(runs=publishing.runs_none()).remove_merge_workflow()
        pushed.append(publishing.tip_on_notes(branch=branch))
        return share_history(git, **commits)

    pushed: list[str] = []
    monkeypatch.setattr(
        GitCommandRunner, "share_history", share_history_once_the_other_pushed
    )

    with pytest.raises(GitCommandFailed):
        propose()

    assert [publishing.tip_on_notes(branch=branch)] == pushed


def test_the_removal_follows_the_notes_repository_s_default_branch(
    installed_merge_workflow,
):
    """The removal follows the notes repository s default branch."""
    notes_path = installed_merge_workflow.checkout.fork_path
    installed_merge_workflow.git(
        GitSubcommand.BRANCH, "trunk", UPSTREAM_BASE, directory=notes_path
    )
    installed_merge_workflow.git(
        GitSubcommand.SYMBOLIC_REFERENCE,
        SymbolicReference.HEAD,
        f"{ReferenceNamespace.BRANCHES}/trunk",
        directory=notes_path,
    )
    client = installed_merge_workflow.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_default_branch="trunk",
    )

    installed_merge_workflow.publication(runs=client).remove_merge_workflow()

    assert client.writes == [
        installed_merge_workflow.merge_workflow_removal_into(base="trunk").opening
    ]


def test_a_default_branch_without_the_merge_workflow_needs_no_removal(published):
    """A default branch without the merge workflow needs no removal."""
    client = published.runs_none()

    step = published.publication(runs=client).remove_merge_workflow()

    assert (step, client.writes) == (None, [])


def test_once_the_removal_is_merged_nothing_about_it_is_left(
    installed_merge_workflow,
):
    """Once the removal is merged nothing about it is left."""
    publication = installed_merge_workflow.publication(
        runs=installed_merge_workflow.runs_none()
    )
    publication.remove_merge_workflow()
    installed_merge_workflow.merge_the_removal()
    client = installed_merge_workflow.runs_none()

    step = installed_merge_workflow.publication(runs=client).remove_merge_workflow()

    assert (step, client.writes) == (None, [])


def test_a_fork_s_merge_workflow_is_left_as_its_upstream_has_it(
    installed_merge_workflow,
):
    """A fork s merge workflow is left as its upstream has it."""
    client = installed_merge_workflow.fork_runs()

    step = installed_merge_workflow.publication(runs=client).remove_merge_workflow()

    assert (step, client.writes) == (None, [])


def test_publishing_proposes_removing_an_installed_merge_workflow(
    installed_merge_workflow,
):
    """Publishing proposes removing an installed merge workflow."""
    report = installed_merge_workflow.publication(
        runs=installed_merge_workflow.runs_none()
    ).publish()

    assert [pending.step for pending in report.pending] == [
        UserStep.TURN_ON_PAGES,
        UserStep.CREATE_TOKEN,
        UserStep.STORE_TOKEN,
        UserStep.REMOVE_MERGE_WORKFLOW,
    ]


def test_a_protected_default_branch_gets_the_removal_on_a_branch_of_its_own(
    publishing,
):
    """
    The removal never goes onto the default branch directly, so it passes the
    repository's checks like any other change.
    """
    publishing.create(repository=publishing.site.repository)
    publishing.publication(runs=publishing.runs_none()).publish()
    install_merge_workflow(publishing)
    hook = publishing.checkout.fork_path / "hooks" / "pre-receive"
    shutil.copy(DatasetLocation.PROTECTED_MAIN_HOOK, hook)
    client = publishing.runs_none()

    publishing.publication(runs=client).remove_merge_workflow()

    assert client.writes == [publishing.merge_workflow_removal.opening]


def pull_request_failures(
    notes: Repository,
) -> list[GitHubCallFailed]:
    """:return: GitHub refusing to open the pull request, and the request getting no
    answer."""
    path = notes.pull_requests_path
    return [
        GitHubRequestFailed(
            status=HTTPStatus.FORBIDDEN,
            detail=DatasetLocation.PULL_REQUEST_REFUSED.read_text(encoding="utf-8"),
            method=HttpMethod.POST,
            path=path,
            credential_origin=CredentialProvider.CALLER,
        ),
        GitHubUnreachableError(method=HttpMethod.POST, path=path, reason=NETWORK_DOWN),
    ]


@pytest.fixture(params=[0, 1], ids=["refused", "unreachable"])
def failed_opening(request, installed_merge_workflow) -> PullRequestOpeningClient:
    """:return: A client failing to open the removal's pull request."""
    client = installed_merge_workflow.runs_none()
    client.failure = pull_request_failures(installed_merge_workflow.notes_repository)[
        request.param
    ]
    return client


def test_an_unopened_pull_request_leaves_opening_it_to_the_user_with_the_reason(
    installed_merge_workflow, failed_opening
):
    """An unopened pull request leaves opening it to the user with the reason."""
    removal = installed_merge_workflow.merge_workflow_removal
    notes = installed_merge_workflow.notes_repository

    pending = installed_merge_workflow.publication(
        runs=failed_opening
    ).remove_merge_workflow()

    assert pending.failure == str(failed_opening.failure)
    assert pending.line == (
        f"gh pr create --repo {notes.full_name} --base {removal.branches.base.name} "
        f"--head {removal.branches.head.name} --fill, then merge it"
    )
    assert pending.browser_steps[0] == (
        f"Open {notes.url}/compare/{removal.branches.base.name}...{removal.branches.head.name}?expand=1."
    )


def test_an_unopened_pull_request_s_reason_is_printed_with_its_step(
    installed_merge_workflow, failed_opening
):
    """An unopened pull request s reason is printed with its step."""
    report = installed_merge_workflow.publication(runs=failed_opening).publish()

    rendered = report.render()

    assert [
        line
        for line in str(failed_opening.failure).splitlines()
        if line not in rendered
    ] == []


# %% refreshing an installed site workflow

FORMER_SITE_WORKFLOW = SiteWorkflow(
    branch_or_tag="v1.2.3",
    registry=Repository(owner="a-registry-owner", name="a-registry"),
)
"""
The branch or tag and registry :attr:`DatasetLocation.FORMER_ADDRESS_SITE_WORKFLOW`
names.
"""


@pytest.fixture
def former_address_site_workflow(published: Publishing) -> Publishing:
    """:return: A site repository whose workflow calls basstler's build where it no
    longer lives."""
    RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=published.checkout.project_root),
            location=published.path_of(repository=published.site.repository).as_uri(),
        ),
        name=PlanSitePublication.initial_branch,
    ).write(
        files={
            SiteWorkflow.location.as_posix(): (
                DatasetLocation.FORMER_ADDRESS_SITE_WORKFLOW.read_text(
                    encoding="utf-8"
                ).rstrip("\n")
            )
        },
        message="Build the plan site",
    )
    return published


def test_a_site_workflow_calling_a_former_address_is_rewritten_as_this_release_writes_it(
    former_address_site_workflow,
):
    """
    A reusable workflow is not found at an address its repository moved from, so every
    build would fail; the branch or tag it runs and its registry stay.
    """
    written = former_address_site_workflow.publication(
        runs=former_address_site_workflow.runs_none()
    ).refresh_site_workflow()

    assert (
        written,
        former_address_site_workflow.file(
            repository=former_address_site_workflow.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        ),
    ) == (True, FORMER_SITE_WORKFLOW.text)


@pytest.fixture
def site_without_daily_build(publishing: Publishing) -> Publishing:
    """:return: A site repository an earlier release published, whose site workflow is
    current but which has no daily workflow."""
    publishing.create(
        repository=publishing.site.repository, branch=PlanSitePublication.initial_branch
    )
    RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=publishing.checkout.project_root),
            location=publishing.path_of(repository=publishing.site.repository).as_uri(),
        ),
        name=PlanSitePublication.initial_branch,
    ).write(
        files={SiteWorkflow.location.as_posix(): FORMER_SITE_WORKFLOW.text},
        message="Build the plan site",
    )
    return publishing


def daily_workflow_of(publishing: Publishing) -> str | None:
    """:return: The daily workflow the site repository holds, ``None`` without one."""
    return publishing.file(
        repository=publishing.site.repository,
        branch=PlanSitePublication.initial_branch,
        path=DailyBuildWorkflow.location.as_posix(),
    )


def test_publishing_writes_the_daily_workflow_beside_the_site_workflow(published):
    """A new site is built on a push and daily."""
    assert daily_workflow_of(published) == DailyBuildWorkflow().text


def test_a_refresh_adds_the_daily_workflow_an_earlier_release_did_not_write(
    site_without_daily_build,
):
    """An existing site is built daily too once its workflows are brought up to date."""
    assert daily_workflow_of(site_without_daily_build) is None

    write = site_without_daily_build.publication(
        runs=site_without_daily_build.runs_none()
    ).prepare_site_workflow_refresh()
    write()

    assert write.replaces_the_build is False
    assert daily_workflow_of(site_without_daily_build) == DailyBuildWorkflow().text


@pytest.mark.usefixtures("session_start_rows")
def test_the_refresh_command_says_when_it_only_added_the_daily_build(
    former_address_site_workflow: Publishing, capsys: pytest.CaptureFixture[str]
):
    """A site whose build was never out of date is not said to have been failing."""
    publishing = former_address_site_workflow
    refresh_site_workflow()
    RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=publishing.checkout.project_root),
            location=publishing.path_of(repository=publishing.site.repository).as_uri(),
        ),
        name=PlanSitePublication.initial_branch,
    ).write(
        files={DailyBuildWorkflow.location.as_posix(): "name: an earlier one"},
        message="Hold an earlier daily workflow",
    )
    capsys.readouterr()

    refresh_site_workflow()

    refresh = SiteWorkflowRefresh(site=publishing.site)
    assert capsys.readouterr().out.rstrip("\n") == (
        refresh.add_daily_build_and_describe(write=lambda: None)
    )
    assert daily_workflow_of(publishing) == DailyBuildWorkflow().text


@pytest.fixture
def daily_build_refused(published: Publishing) -> Publishing:
    """:return: A site repository with an outdated daily workflow, which refuses every
    push, as GitHub refuses someone who may only read it."""
    site_repository = published.path_of(repository=published.site.repository)
    RemoteBranch(
        repository=GitHubRemote(
            git=GitCommandRunner(working_directory=published.checkout.project_root),
            location=site_repository.as_uri(),
        ),
        name=PlanSitePublication.initial_branch,
    ).write(
        files={DailyBuildWorkflow.location.as_posix(): "name: an earlier one"},
        message="Hold an earlier daily workflow",
    )
    shutil.copy(
        DatasetLocation.WRITE_ACCESS_REFUSING_HOOK,
        site_repository / "hooks" / "pre-receive",
    )
    return published


def test_says_who_can_add_the_daily_build_a_reader_may_not_push(
    daily_build_refused, session_start_rows
):
    """
    Someone who may only read the site repository cannot add it, at any session start,
    so the row names the access it takes instead of a check that failed.
    """
    (row,) = session_start_rows(SiteWorkflowUpdate())

    site = daily_build_refused.site
    assert row.line == SiteWorkflowRefresh(site=site).describe_missing_daily_build()
    assert not row.line.startswith(NOT_CHECKED_PREFIX)


def test_a_daily_build_refused_for_another_reason_is_still_an_error(
    daily_build_refused,
):
    """
    Write access would not help a token without the workflow scope.
    """
    shutil.copy(
        DatasetLocation.WORKFLOW_SCOPE_REFUSING_HOOK,
        daily_build_refused.path_of(repository=daily_build_refused.site.repository)
        / "hooks"
        / "pre-receive",
    )
    write = daily_build_refused.publication(
        runs=daily_build_refused.runs_none()
    ).prepare_site_workflow_refresh()

    with pytest.raises(PublicationPushRefusedError):
        SiteWorkflowRefresh(site=daily_build_refused.site).carry_out(write=write)


def test_a_reader_s_push_over_ssh_is_read_as_missing_write_access():
    """
    SSH gives no HTTP status, only GitHub's own words.
    """
    refused = refused_push(DatasetLocation.PUSH_REFUSED_WITHOUT_WRITE_ACCESS_OVER_SSH)

    assert WriteAccessRefusal.is_reported_in(error_output=refused.detail)


def test_a_current_site_workflow_needs_no_refresh(published):
    """A current site workflow needs no refresh."""
    written = published.publication(runs=published.runs_none()).refresh_site_workflow()

    assert written is False


def test_a_site_repository_without_the_workflow_is_left_to_publication(publishing):
    """A site repository without the workflow is left to publication."""
    publishing.create(repository=publishing.site.repository)

    written = publishing.publication(
        runs=publishing.runs_none()
    ).refresh_site_workflow()

    assert written is False


def test_a_missing_site_repository_is_left_to_publication(publishing):
    """A missing site repository is left to publication."""
    written = publishing.publication(
        runs=publishing.runs_none()
    ).refresh_site_workflow()

    assert written is False


def test_reading_whether_the_site_workflow_is_out_of_date_writes_nothing(
    former_address_site_workflow,
):
    """
    A session start leaves the reading behind at its deadline.
    """
    publishing = former_address_site_workflow
    site_repository = publishing.path_of(repository=publishing.site.repository)
    before = publishing.git(
        GitSubcommand.FOR_EACH_REFERENCE, directory=site_repository
    ).stdout

    write = publishing.publication(
        runs=publishing.runs_none()
    ).prepare_site_workflow_refresh()

    assert (
        publishing.git(
            GitSubcommand.FOR_EACH_REFERENCE, directory=site_repository
        ).stdout
        == before
    )
    write()
    assert (
        publishing.git(
            GitSubcommand.FOR_EACH_REFERENCE, directory=site_repository
        ).stdout
        != before
    )


# %% a session start keeping the plan site's workflows current


@pytest.fixture
def session_start_rows(
    published: Publishing, monkeypatch: pytest.MonkeyPatch
) -> Callable[[SiteRepositoryChange], tuple[SummaryRow, ...]]:
    """
    :return: What runs, in the published clone, a session start of the latest release
        with only the step it is given, and answers its rows.
    """
    project_root = published.checkout.project_root
    GitCommandRunner(working_directory=project_root).run(
        RemoteSubcommand.FETCH,
        RemoteName.ORIGIN,
        f"{NOTES_BRANCH}:{FetchedBranchReference.PERSONAL_NOTES}",
    )
    monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(project_root))
    # Only an installed basstler has a release, and this distribution's suite runs without.
    monkeypatch.setattr(
        ReleaseVersion, "installed", lambda: ReleaseVersion(major=4, minor=8, patch=0)
    )
    monkeypatch.setattr(PublishedReleases, "is_ahead_of", lambda self, installed: False)
    for module in (site_workflow_refresh, merge_workflow_removal):
        monkeypatch.setattr(
            module,
            "clone_publication",
            lambda *arguments: published.publication(runs=published.runs_none()),
        )
    return lambda step: SessionStart(playbook=Playbook(components=(step,))).run(
        project_root=project_root, deadline_seconds=PATIENCE_SECONDS
    )


def test_says_the_site_workflow_was_brought_up_to_date(
    former_address_site_workflow, session_start_rows
):
    """
    A site workflow calling basstler's build where it no longer lives fails every
    build, so the session rewrites it and says so.
    """
    publishing = former_address_site_workflow
    site_repository = publishing.site.repository

    rows = session_start_rows(SiteWorkflowUpdate())

    written = TextFile(path=DatasetLocation.SITE_WORKFLOW_REFRESH_OUTPUT).read().strip()
    assert rows == (
        SummaryRow(
            summary_label=SiteWorkflowUpdate.summary_label,
            line=written.replace("an-owner/a-site", site_repository.full_name),
        ),
    )
    assert (
        publishing.file(
            repository=site_repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == FORMER_SITE_WORKFLOW.text
    )


@pytest.mark.usefixtures("session_start_rows")
def test_the_refresh_command_writes_the_site_workflow_and_prints_that_it_did(
    former_address_site_workflow: Publishing, capsys: pytest.CaptureFixture[str]
):
    """
    Run by hand, as a session start that could not check says to, the command does what
    the session start would have.
    """
    publishing = former_address_site_workflow
    refresh = SiteWorkflowRefresh(site=publishing.site)

    refresh_site_workflow()

    assert (
        capsys.readouterr().out.rstrip("\n"),
        publishing.file(
            repository=publishing.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        ),
    ) == (refresh.write_and_describe(write=lambda: None), FORMER_SITE_WORKFLOW.text)


def test_says_nothing_of_the_site_workflow_when_it_is_current(session_start_rows):
    """
    Most sessions find nothing to write.
    """
    assert session_start_rows(SiteWorkflowUpdate()) == ()


def test_says_how_to_check_the_site_workflow_by_hand_when_the_check_fails(
    session_start_rows, monkeypatch
):
    """
    A site workflow left unread may be failing every build.
    """
    failure = "GitHub refused the read"
    monkeypatch.setattr(
        PublishedReleases, "is_ahead_of", Mock(side_effect=ConnectionError(failure))
    )

    (row,) = session_start_rows(SiteWorkflowUpdate())

    assert row.line.startswith(NOT_CHECKED_PREFIX)
    assert failure in row.line
    assert site_workflow_refresh.__name__ in row.line


def test_says_the_pull_request_that_removes_the_merge_workflow(
    installed_merge_workflow, session_start_rows
):
    """
    The merge workflow an earlier release installed fails to start on every pull
    request, so the session says what to merge to remove it.
    """
    (row,) = session_start_rows(MergeWorkflowCleanup())

    step = installed_merge_workflow.merge_workflow_removal.pending(
        github=installed_merge_workflow.runs_none()
    )
    assert "\n".join((row.line, *row.details)) == (
        MergeWorkflowRemovalNotice.explain(step=step)
    )
    assert any(step.line in detail for detail in row.details)
    assert installed_merge_workflow.tip_on_notes(
        branch=PlanSitePublication.merge_workflow_branch
    )


def test_says_nothing_of_the_merge_workflow_when_none_is_installed(session_start_rows):
    """
    No release since installs one.
    """
    assert session_start_rows(MergeWorkflowCleanup()) == ()


def test_says_how_to_remove_the_merge_workflow_by_hand_when_the_check_fails(
    session_start_rows, monkeypatch
):
    """
    A merge workflow left unseen fails on every pull request.
    """
    failure = "GitHub refused the read"
    monkeypatch.setattr(
        merge_workflow_removal,
        "clone_publication",
        Mock(side_effect=ConnectionError(failure)),
    )

    (row,) = session_start_rows(MergeWorkflowCleanup())

    assert row.line.startswith(NOT_CHECKED_PREFIX)
    assert failure in row.line
    assert merge_workflow_removal.__name__ in row.line


def test_reading_whether_there_is_a_merge_workflow_to_remove_writes_nothing(
    installed_merge_workflow,
):
    """
    A session start leaves the reading behind at its deadline.
    """
    client = installed_merge_workflow.runs_none()
    notes = installed_merge_workflow.checkout.fork_path
    before = installed_merge_workflow.git(
        GitSubcommand.FOR_EACH_REFERENCE, directory=notes
    ).stdout

    propose = installed_merge_workflow.publication(
        runs=client
    ).prepare_merge_workflow_removal()

    assert (
        installed_merge_workflow.git(
            GitSubcommand.FOR_EACH_REFERENCE, directory=notes
        ).stdout
        == before
    )
    assert client.writes == []
    propose()
    assert client.writes == [installed_merge_workflow.merge_workflow_removal.opening]


@dataclass(frozen=True, kw_only=True)
class HeldPush:
    """
    A push to a bare repository, which its hook holds until it is let go.
    """

    repository: Path
    """
    The bare repository.
    """

    @property
    def arrival(self) -> Path:
        """
        The file the hook writes when a push has arrived.
        """
        return self.repository / "push-held"

    def install(self) -> None:
        """
        Hold every push to the repository from now on.
        """
        hook = self.repository / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        shutil.copyfile(Path(__file__).parent / "push-held-until-let-go.sh", hook)
        hook.chmod(0o755)

    def let_go(self) -> None:
        """
        Let the held push, and every later one, through.
        """
        (self.repository / "let-push-go").touch()


@pytest.fixture
def hold_pushes() -> Iterator[Callable[..., HeldPush]]:
    """
    :return: What holds every push to a bare repository, let go of at the latest once
        the test is over.
    """
    held = []

    def hold(*, repository: Path) -> HeldPush:
        """
        :param repository: The bare repository.
        :return: The next push to it.
        """
        held.append(HeldPush(repository=repository))
        held[-1].install()
        return held[-1]

    yield hold
    for push in held:
        push.let_go()


def row_waited_for(
    *,
    session_start: Callable[[], tuple[SummaryRow, ...]],
    held_push: HeldPush,
    monkeypatch: pytest.MonkeyPatch,
) -> SummaryRow:
    """
    :param session_start: A session start whose one step pushes.
    :param held_push: The push, during which the deadline passes.
    :return: The step's row, once the session start waited for the push to be let go.
    """
    monkeypatch.setattr(
        Deadline,
        "after",
        lambda *, seconds: DeadlineOnceMarked(end=0.0, marker=held_push.arrival),
    )
    with ThreadPoolExecutor() as executor:
        rows = executor.submit(session_start)
        wait_until(held_push.arrival.exists)
        # Long enough for a session start that does not wait to end; one that does
        # wait cannot end before the push is let go.
        wait((rows,), timeout=1.0)
        ended_before_the_push = rows.done()
        held_push.let_go()
    assert not ended_before_the_push
    (row,) = rows.result()
    return row


def test_a_write_of_the_site_workflow_that_has_begun_is_waited_for(
    former_address_site_workflow, session_start_rows, hold_pushes, monkeypatch
):
    """
    The deadline passes while the site repository holds the push, and the session start
    still ends only with the workflow written.
    """
    publishing = former_address_site_workflow
    site_repository = publishing.site.repository

    row = row_waited_for(
        session_start=lambda: session_start_rows(SiteWorkflowUpdate()),
        held_push=hold_pushes(
            repository=publishing.path_of(repository=site_repository)
        ),
        monkeypatch=monkeypatch,
    )

    assert not row.line.startswith(NOT_CHECKED_PREFIX)
    assert (
        publishing.file(
            repository=site_repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == FORMER_SITE_WORKFLOW.text
    )


def test_a_proposal_to_remove_the_merge_workflow_that_has_begun_is_waited_for(
    installed_merge_workflow, session_start_rows, hold_pushes, monkeypatch
):
    """
    The deadline passes while the notes repository holds the push of the branch, and the
    session start still ends only with the pull request opened.
    """
    row = row_waited_for(
        session_start=lambda: session_start_rows(MergeWorkflowCleanup()),
        held_push=hold_pushes(repository=installed_merge_workflow.checkout.fork_path),
        monkeypatch=monkeypatch,
    )

    assert not row.line.startswith(NOT_CHECKED_PREFIX)
    assert installed_merge_workflow.tip_on_notes(
        branch=PlanSitePublication.merge_workflow_branch
    )


# %% a private repository the build reads


@pytest.fixture
def private_publishing(publishing: Publishing) -> Publishing:
    """:return: A notes repository with an empty site repository, for a test to
    decide which repositories are private."""
    publishing.create(repository=publishing.site.repository)
    return publishing


def private_runs(
    publishing: Publishing, secret_refusal: GitHubCallFailed | None = None
) -> PullRequestOpeningClient:
    """
    :param publishing: The private notes repository.
    :param secret_refusal: Why reading the site repository's read token is refused,
        ``None`` when it is stored.
    :return: A client answering as :meth:`Publishing.runs` does for a private notes
        repository.
    """
    client = publishing.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_details=DatasetLocation.REPOSITORY_PRIVATE,
    )
    secret_path = PlanSiteSecret.READ_TOKEN.path_on(
        repository=publishing.site.repository
    )
    if secret_refusal is None:
        client.responses[secret_path] = json.loads(
            DatasetLocation.PLAN_SITE_READ_TOKEN_STORED.read_text(encoding="utf-8")
        )
    else:
        client.refusals[secret_path] = secret_refusal
    return client


def secret_refused(publishing: Publishing, status: HTTPStatus) -> GitHubRequestFailed:
    """
    :param publishing: The private notes repository.
    :param status: The status GitHub refuses the site repository's read token with.
    :return: The refusal.
    """
    return refusal_of(
        PlanSiteSecret.READ_TOKEN.path_on(repository=publishing.site.repository), status
    )


def test_a_private_notes_repository_without_a_read_token_writes_nothing(
    private_publishing,
):
    """
    Without the token, the build could not read the notes, so nothing is written.
    """
    runs = private_runs(
        private_publishing, secret_refused(private_publishing, HTTPStatus.NOT_FOUND)
    )

    report = private_publishing.publication(runs=runs).publish()

    assert report.written == []
    assert report.pending == [
        PrivateRepositoryAccess(
            site=private_publishing.site,
            private_repositories=(private_publishing.notes_repository,),
        ).pending
    ]


def test_a_private_notes_repository_with_a_read_token_is_published(
    private_publishing,
):
    """
    With the token stored, publishing goes ahead and asks nothing about access.
    """
    report = private_publishing.publication(
        runs=private_runs(private_publishing)
    ).publish()

    assert (
        private_publishing.file(
            repository=private_publishing.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == SiteWorkflow(
            branch_or_tag=BRANCH_OR_TAG, registry=private_publishing.notes_repository
        ).text
    )
    assert UserStep.GIVE_BUILD_READ_ACCESS not in [
        pending.step for pending in report.pending
    ]


def test_an_unreadable_read_token_is_published_and_left_to_the_user_to_check(
    private_publishing,
):
    """
    A token that may be stored is not a reason to hold the files back.
    """
    refusal = secret_refused(private_publishing, HTTPStatus.FORBIDDEN)
    runs = private_runs(private_publishing, refusal)

    report = private_publishing.publication(runs=runs).publish()

    assert (
        private_publishing.file(
            repository=private_publishing.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == SiteWorkflow(
            branch_or_tag=BRANCH_OR_TAG, registry=private_publishing.notes_repository
        ).text
    )
    assert (
        PrivateRepositoryAccess(
            site=private_publishing.site,
            private_repositories=(private_publishing.notes_repository,),
            secret_refusal=refusal,
        ).pending
        in report.pending
    )


def test_a_public_notes_repository_never_reads_the_read_token(published):
    """
    Public notes need no token, so publishing never asks for the secret.
    """
    runs = published.runs_none()

    published.publication(runs=runs).publish()

    assert PlanSiteSecret.READ_TOKEN.path_on(
        repository=published.site.repository
    ) not in (runs.calls)


WORK_REPOSITORY = Repository(owner="an-organization", name="private-work")
"""
A private repository of another owner that a plan's items are on.
"""


def plan_naming(publishing: Publishing, repository: Repository) -> None:
    """
    Save a plan on the notes branch whose item is on *repository*.
    """
    manifest = {
        "id": "a-plan",
        "default_repository": publishing.notes_repository.full_name,
        "items": [{"id": "an-item", "repository": repository.full_name}],
    }
    notes_branch_of(publishing.checkout).write(
        files={
            (ProjectLocation.PLANS / "a-plan" / PlanDocument.MANIFEST).as_posix(): (
                yaml.safe_dump(manifest, sort_keys=False).rstrip("\n")
            )
        },
        message="Save a plan",
    )


def test_a_private_repository_a_plan_names_without_a_read_token_writes_nothing(
    private_publishing,
):
    """
    The notes are public, but the build could not read the items' pull requests.
    """
    plan_naming(private_publishing, WORK_REPOSITORY)
    runs = private_publishing.runs_none()
    runs.responses[WORK_REPOSITORY.api_path] = json.loads(
        DatasetLocation.REPOSITORY_PRIVATE.read_text(encoding="utf-8")
    )
    runs.refusals[
        PlanSiteSecret.READ_TOKEN.path_on(repository=private_publishing.site.repository)
    ] = secret_refused(private_publishing, HTTPStatus.NOT_FOUND)

    report = private_publishing.publication(runs=runs).publish()

    assert report.written == []
    assert report.pending == [
        PrivateRepositoryAccess(
            site=private_publishing.site, private_repositories=(WORK_REPOSITORY,)
        ).pending
    ]


@pytest.fixture
def registering_beside_private_work(
    published: Publishing, tmp_path: Path
) -> tuple[Publishing, PullRequestOpeningClient]:
    """
    :return: A public repository about to register on a site whose registry plans on
        the private :data:`WORK_REPOSITORY`, without the read token, and the client it
        publishes with.
    """
    plan_naming(published, WORK_REPOSITORY)
    second = ForkCheckout.create(parent_directory=tmp_path / "second")
    second_repository = Repository(
        owner=published.notes_repository.owner, name="another"
    )
    published.create(repository=second_repository)
    second.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        published.path_of(repository=second_repository).as_uri(),
    )
    second_publishing = Publishing(checkout=second, root=published.root)
    runs = second_publishing.runs_none()
    runs.responses[WORK_REPOSITORY.api_path] = json.loads(
        DatasetLocation.REPOSITORY_PRIVATE.read_text(encoding="utf-8")
    )
    runs.refusals[
        PlanSiteSecret.READ_TOKEN.path_on(repository=second_publishing.site.repository)
    ] = secret_refused(second_publishing, HTTPStatus.NOT_FOUND)
    return second_publishing, runs


def test_a_private_repository_already_on_the_site_does_not_hold_back_a_registration(
    registering_beside_private_work,
):
    """
    The build already reads the other repository's private work, so the new one is
    registered anyway.
    """
    second_publishing, runs = registering_beside_private_work

    second_publishing.publication(runs=runs).publish()

    hub = second_publishing.hub_on(repository=second_publishing.notes_repository)
    assert hub.repositories == [
        hub.registry,
        second_publishing.notes_repository.full_name,
    ]


def test_a_private_repository_already_on_the_site_is_left_as_the_read_access_step(
    registering_beside_private_work,
):
    """A private repository already on the site is left as the read access step."""
    second_publishing, runs = registering_beside_private_work

    report = second_publishing.publication(runs=runs).publish()

    assert (
        PrivateRepositoryAccess(
            site=second_publishing.site, private_repositories=(WORK_REPOSITORY,)
        ).pending
        in report.pending
    )


def test_a_repository_on_the_site_whose_plans_cannot_be_read_is_named(
    published: Publishing, capsys: pytest.CaptureFixture[str]
):
    """
    The private repositories its plans name are not known, which stops nothing.
    """
    unreachable = Repository(owner="an-owner", name="gone")
    hub = published.hub_on(repository=published.notes_repository)
    notes_branch_of(published.checkout).write(
        files={
            SiteProjectLocation.PLAN_HUB.as_posix(): replace(
                hub, repositories=[*hub.repositories, unreachable.full_name]
            ).to_text()
        },
        message="List a repository that cannot be reached",
    )

    runs = published.runs_none()
    runs.responses[unreachable.api_path] = json.loads(
        TextFile(path=DatasetLocation.REPOSITORY_NOT_FORK).read()
    )

    published.publication(runs=runs).publish()

    warning, *_ = capsys.readouterr().err.splitlines()
    assert unreachable.full_name in warning


def test_a_repository_whose_details_are_refused_is_published_and_left_to_check(
    private_publishing,
):
    """
    A repository the credential may not read could be public, so nothing is held back.
    """
    plan_naming(private_publishing, WORK_REPOSITORY)
    runs = private_publishing.runs_none()
    refusal = GitHubRequestFailed(
        status=HTTPStatus.NOT_FOUND,
        detail="",
        method=HttpMethod.GET,
        path=WORK_REPOSITORY.api_path,
        credential_origin=CredentialProvider.CALLER,
    )
    runs.refusals[WORK_REPOSITORY.api_path] = refusal
    runs.refusals[
        PlanSiteSecret.READ_TOKEN.path_on(repository=private_publishing.site.repository)
    ] = secret_refused(private_publishing, HTTPStatus.NOT_FOUND)

    report = private_publishing.publication(runs=runs).publish()

    assert (
        private_publishing.file(
            repository=private_publishing.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        == SiteWorkflow(
            branch_or_tag=BRANCH_OR_TAG, registry=private_publishing.notes_repository
        ).text
    )
    assert (
        PrivateRepositoryAccess(
            site=private_publishing.site,
            private_repositories=(),
            unreadable_repositories={WORK_REPOSITORY: refusal},
        ).pending
        in report.pending
    )


def test_private_repositories_of_several_owners_need_a_classic_token():
    """
    A fine-grained token reads the repositories of one owner only.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    access = PrivateRepositoryAccess(
        site=site,
        private_repositories=(
            Repository(owner="an-owner", name="notes"),
            WORK_REPOSITORY,
        ),
    )

    assert access.pending.browser_steps[0] == (f"Open {NewTokenPage.CLASSIC.url}.")


def test_a_classic_token_is_asked_for_with_a_warning_that_it_can_also_write():
    """
    A classic token has no read-only repository scope, so the step says what it allows.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    access = PrivateRepositoryAccess(
        site=site,
        private_repositories=(
            Repository(owner="an-owner", name="notes"),
            WORK_REPOSITORY,
        ),
    )

    assert PrivateRepositoryAccess.classic_token_warning in access.pending.warning


def test_a_fine_grained_token_is_asked_for_without_the_classic_token_warning():
    """
    Private repositories of one owner get a read-only token, which writes nothing.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    access = PrivateRepositoryAccess(
        site=site, private_repositories=(Repository(owner="an-owner", name="notes"),)
    )

    assert PrivateRepositoryAccess.classic_token_warning not in access.pending.warning


def test_one_owner_spelled_in_two_letter_cases_needs_only_a_fine_grained_token():
    """
    GitHub ignores the letter case of an owner, so one read-only token reads both.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    access = PrivateRepositoryAccess(
        site=site,
        private_repositories=(
            Repository(owner="an-owner", name="notes"),
            Repository(owner="An-Owner", name="work"),
        ),
    )

    assert access.pending.browser_steps[0] == f"Open {NewTokenPage.FINE_GRAINED.url}."


def test_the_read_access_step_warns_that_the_public_site_shows_those_repositories():
    """
    The token lets the build put what it reads from the private repositories on a
    public site, so the step names the site and every repository it would expose.
    """
    site = SiteRepository(repository=Repository(owner="an-owner", name="plans"))
    notes = Repository(owner="an-owner", name="notes")
    access = PrivateRepositoryAccess(
        site=site, private_repositories=(notes, WORK_REPOSITORY)
    )

    warning = access.pending.warning

    assert all(
        name in warning
        for name in (site.site_url, notes.full_name, WORK_REPOSITORY.full_name)
    )


def test_the_site_workflow_passes_the_read_token_to_the_build():
    """
    The site repository's secret reaches the build under the name the build accepts.
    """
    workflow = SiteWorkflow(
        branch_or_tag=BRANCH_OR_TAG,
        registry=Repository(owner="an-owner", name="a-registry"),
    )

    job = WorkflowFile.from_yaml(workflow_text=workflow.text).jobs[PlanSiteJob.BUILD]

    assert job.secrets == {
        BuildSecret.READ_TOKEN: f"${{{{ secrets.{PlanSiteSecret.READ_TOKEN} }}}}"
    }


# %% a fork


@pytest.fixture
def published_fork(publishing: Publishing) -> Publishing:
    """:return: A notes repository that is a fork, published once."""
    publishing.create(repository=publishing.site.repository)
    publishing.publication(runs=publishing.fork_runs()).publish()
    return publishing


def test_a_fork_still_gets_the_dispatch_workflow(published_fork):
    """A fork still gets the dispatch workflow."""
    assert published_fork.file(
        repository=published_fork.notes_repository,
        branch=NOTES_BRANCH,
        path=DispatchWorkflow.location.as_posix(),
    ) == (
        DispatchWorkflow(
            notes_repository=published_fork.notes_repository,
            notes_branch=NOTES_BRANCH,
            site=published_fork.site,
        ).text
    )


# %% re-running


def test_publishing_again_writes_nothing(published):
    """Publishing again writes nothing."""
    report = published.publication(runs=published.runs_none()).publish()

    assert report.written == []


def test_without_successful_runs_pages_and_the_token_are_left_to_the_user(published):
    """Without successful runs pages and the token are left to the user."""
    report = published.publication(runs=published.runs_none()).publish()

    assert [pending.step for pending in report.pending] == [
        UserStep.TURN_ON_PAGES,
        UserStep.CREATE_TOKEN,
        UserStep.STORE_TOKEN,
    ]


def test_once_both_workflows_succeeded_nothing_is_left(published):
    """Once both workflows succeeded nothing is left."""
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
    )

    assert published.publication(runs=runs).publish().complete


def runs_with_token(
    published: Publishing, *, notes_listing: DatasetLocation, token: DatasetLocation
) -> PullRequestOpeningClient:
    """
    :param published: The published repositories.
    :param notes_listing: The recorded dispatch runs.
    :param token: The recorded metadata of the token starting the build.
    :return: A client answering with them, and with a site run going on after a success.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_WAITING, notes_listing=notes_listing
    )
    token_path = PlanSiteSecret.TOKEN.path_on(repository=published.notes_repository)
    runs.responses[token_path] = json.loads(TextFile(path=token).read())
    return runs


def test_a_run_that_has_not_ended_leaves_nothing_to_the_user(published):
    """
    A run still running after a succeeded one asks for no token and no Pages setting.
    """
    runs = runs_with_token(
        published,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING,
        token=DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE,
    )

    assert [
        pending.step for pending in published.publication(runs=runs).publish().pending
    ] == []


@pytest.mark.parametrize(
    ("notes_listing", "token"),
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
def test_a_result_that_no_longer_tells_leaves_the_run_to_wait_for(
    published, notes_listing, token
):
    """
    With a run cancelled or a token stored since the last result, publishing waits for
    the queued run, neither complete nor asking for the token.
    """
    runs = runs_with_token(published, notes_listing=notes_listing, token=token)

    assert [
        pending.step for pending in published.publication(runs=runs).publish().pending
    ] == [UserStep.WAIT_FOR_RUN]


def test_a_first_run_that_has_not_ended_is_waited_for(published):
    """
    While the only dispatch run is still running, no token is asked for again.
    """
    runs = runs_with_token(
        published,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FIRST_RUNNING,
        token=DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE,
    )

    [waiting] = published.publication(runs=runs).publish().pending

    assert waiting.step is UserStep.WAIT_FOR_RUN
    assert waiting.line == (
        f"gh run watch {waiting.latest_run.identifier} --repo "
        f"{published.notes_repository.full_name}"
    )


@pytest.mark.parametrize(
    "notes_listing",
    [
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FIRST_RUNNING,
        DatasetLocation.PLAN_SITE_DISPATCH_RUNS_REPLACED,
    ],
    ids=["none ended", "the last one that ended was cancelled"],
)
def test_the_token_is_not_read_while_no_run_with_a_result_could_have_used_it(
    published, notes_listing
):
    """
    Whenever the token was stored, publishing waits for the run that has not ended.
    """
    runs = runs_with_token(
        published,
        notes_listing=notes_listing,
        token=DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE,
    )

    published.publication(runs=runs).publish()

    token_path = PlanSiteSecret.TOKEN.path_on(repository=published.notes_repository)
    assert token_path not in runs.calls


@pytest.mark.parametrize(
    ("status", "steps"),
    [
        (HTTPStatus.NOT_FOUND, [UserStep.CREATE_TOKEN, UserStep.STORE_TOKEN]),
        (HTTPStatus.FORBIDDEN, []),
    ],
    ids=["not stored", "not known"],
)
def test_a_token_no_longer_stored_is_left_to_the_user_after_a_success(
    published, status, steps
):
    """
    The run that succeeded used a token the repository holds no more, so the queued one
    has none.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_WAITING,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING,
    )
    token_path = PlanSiteSecret.TOKEN.path_on(repository=published.notes_repository)
    runs.refusals[token_path] = refusal_of(token_path, status)

    assert [
        pending.step for pending in published.publication(runs=runs).publish().pending
    ] == steps


def test_the_steps_for_a_token_no_longer_stored_say_which_repository_lacks_it(
    published,
):
    """
    Where the repository's organization stores one, the reader sees why it is asked for.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_WAITING,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_WAITING,
    )
    repository = published.notes_repository
    token_path = PlanSiteSecret.TOKEN.path_on(repository=repository)
    runs.refusals[token_path] = refusal_of(token_path, HTTPStatus.NOT_FOUND)

    pending = published.publication(runs=runs).publish().pending

    reason = f"{repository.full_name} stores no {PlanSiteSecret.TOKEN} itself"
    assert [reason in step.render() for step in pending] == [True, True]


def test_a_failed_latest_dispatch_leaves_the_token_to_the_user(published):
    """A failed latest dispatch leaves the token to the user."""
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
    )

    report = published.publication(runs=runs).publish()

    assert [pending.step for pending in report.pending] == [
        UserStep.CREATE_TOKEN,
        UserStep.STORE_TOKEN,
    ]


@dataclass(kw_only=True)
class RefusingRestClient(GitHubReader):
    """
    A client for which GitHub refuses every request, as it does for a repository the
    session has no access to.
    """

    def get(self, *, path: str):
        raise GitHubRequestFailed(
            status=HTTPStatus.FORBIDDEN,
            detail="",
            method=HttpMethod.GET,
            path=path,
            credential_origin=CredentialProvider.CALLER,
        )

    def get_pages(self, *, path: str):
        raise GitHubRequestFailed(
            status=HTTPStatus.FORBIDDEN,
            detail="",
            method=HttpMethod.GET,
            path=path,
            credential_origin=CredentialProvider.CALLER,
        )


def test_runs_that_cannot_be_read_stop_the_publication_before_anything_is_written(
    publishing,
):
    """
    Unreadable run listings stop publication before any file is written.
    """
    publishing.create(repository=publishing.site.repository)

    with pytest.raises(GitHubRequestFailed):
        publishing.publication(runs=RefusingRestClient()).publish()

    assert (
        publishing.file(
            repository=publishing.notes_repository,
            branch=NOTES_BRANCH,
            path=DispatchWorkflow.location.as_posix(),
        )
        is None
    )
    assert (
        publishing.file(
            repository=publishing.site.repository,
            branch=PlanSitePublication.initial_branch,
            path=SiteWorkflow.location.as_posix(),
        )
        is None
    )


def test_a_refused_read_ends_the_command_with_the_error_s_own_exit_status(publishing):
    """A refused read ends the command with the error s own exit status."""
    publishing.create(repository=publishing.site.repository)

    exit_status = publishing.publication(runs=RefusingRestClient()).run()

    assert exit_status == GitHubRequestFailed.exit_code


def test_a_command_with_steps_left_ends_with_the_incomplete_exit_status(published):
    """A command with steps left ends with the incomplete exit status."""
    assert published.publication(runs=published.runs_none()).run() == 1


def test_a_command_with_nothing_left_ends_successfully(published):
    """A command with nothing left ends successfully."""
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
    )

    assert published.publication(runs=runs).run() == 0


# %% the steps in the browser


def pending_step(report, step: UserStep):
    """:return: The step *step* of *report*."""
    return next(pending for pending in report.pending if pending.step is step)


def test_creating_the_site_repository_points_at_github_s_new_repository_page(
    publishing,
):
    """Creating the site repository points at github s new repository page."""
    report = publishing.publication(runs=publishing.runs_none()).publish()

    browser_steps = pending_step(report, UserStep.CREATE_SITE_REPOSITORY).browser_steps

    assert f"{GitHubAddress.WEB}/new" in browser_steps[0]
    assert any(publishing.site.repository.name in step for step in browser_steps)


def test_turning_on_pages_points_at_the_site_repository_s_pages_settings(published):
    """Turning on pages points at the site repository s pages settings."""
    report = published.publication(runs=published.runs_none()).publish()

    browser_steps = pending_step(report, UserStep.TURN_ON_PAGES).browser_steps

    assert f"{published.site.repository.url}/settings/pages" in browser_steps[0]


def test_creating_the_token_walks_through_scoping_it_to_the_site_repository_only(
    published,
):
    """
    The token only starts the site's build, so it needs no access to a notes repository,
    and a repository joining the site needs no new token.
    """
    report = published.publication(runs=published.runs_none()).publish()

    browser_steps = pending_step(report, UserStep.CREATE_TOKEN).browser_steps

    text = "\n".join(browser_steps)
    assert published.site.token_form_url() in text
    assert published.site.repository.full_name in text
    assert published.notes_repository.full_name not in text


def test_creating_a_token_has_no_command_line_because_github_offers_none(published):
    """Creating a token has no command line because github offers none."""
    report = published.publication(runs=published.runs_none()).publish()

    assert pending_step(report, UserStep.CREATE_TOKEN).line is None


def test_storing_the_token_is_the_command_that_stores_and_proves_it_everywhere(
    published,
):
    """Storing the token is the command that stores and proves it everywhere."""
    report = published.publication(runs=published.runs_none()).publish()

    line = pending_step(report, UserStep.STORE_TOKEN).line

    assert line == f"{sys.executable} -m {token_storage.__name__}"


def test_storing_the_token_in_the_browser_opens_each_registered_repository_s_secret_page(
    published,
):
    """
    Storing the token in the browser opens each registered repository s secret page.
    """
    report = published.publication(runs=published.runs_none()).publish()

    text = "\n".join(pending_step(report, UserStep.STORE_TOKEN).browser_steps)

    assert f"{published.notes_repository.url}/settings/secrets/actions/new" in text
    assert PlanSiteSecret.TOKEN in text


# %% storing the token from a cloud session

TYPED_TOKEN = "github_pat_typed"
"""
The token typed at the store command's hidden prompt.
"""


class RecordingGitHubVariable(StrEnum):
    """
    The environment variables :attr:`DatasetLocation.RECORDING_GH` reads.
    """

    CALLS = "GH_CALLS"
    """
    The file each call is appended to.
    """

    WORKFLOW_RUN_STATUS = "GH_WORKFLOW_RUN_STATUS"
    """
    The status a workflow run exits with.
    """


def run_cloud_store_command(
    published, tmp_path: Path, monkeypatch, workflow_run_status: int = 0
) -> list[str]:
    """
    Run the store step's command of a cloud session's publication with a recording
    ``gh``, typing :data:`TYPED_TOKEN` at its prompt.

    :return: The recorded ``gh`` calls, one ``GH_TOKEN|arguments|standard input`` each.
    """
    report = published.publication(
        runs=published.runs_none(), in_cloud_session=True
    ).publish()
    command = pending_step(report, UserStep.STORE_TOKEN).line
    executables = tmp_path / "bin"
    executables.mkdir()
    (executables / "gh").symlink_to(DatasetLocation.RECORDING_GH)
    calls = tmp_path / "gh-calls"
    monkeypatch.delenv(GitHubCredentialVariable.GH_TOKEN, raising=False)
    monkeypatch.setenv("PATH", f"{executables}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv(RecordingGitHubVariable.CALLS, str(calls))
    monkeypatch.setenv(
        RecordingGitHubVariable.WORKFLOW_RUN_STATUS, str(workflow_run_status)
    )
    subprocess.run(["sh", "-c", command], input=f"{TYPED_TOKEN}\n", encoding="utf-8")
    return calls.read_text(encoding="utf-8").splitlines()


def test_a_cloud_session_s_store_command_runs_without_this_session_s_python(published):
    """
    A cloud session's user runs the command on their own computer, where this session's
    interpreter does not exist.
    """
    report = published.publication(
        runs=published.runs_none(), in_cloud_session=True
    ).publish()

    assert sys.executable not in pending_step(report, UserStep.STORE_TOKEN).line


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_cloud_session_s_store_command_proves_the_token_by_starting_the_build(
    published, tmp_path, monkeypatch
):
    """
    The typed token starts the site's build first, as the dispatch workflow does.
    """
    calls = run_cloud_store_command(published, tmp_path, monkeypatch)

    assert calls[0] == (
        f"{TYPED_TOKEN}|workflow run {SiteWorkflow.location.name} "
        f"{GitHubCommandLineOption.REPOSITORY} {published.site.repository.full_name}|"
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_cloud_session_s_store_command_stores_the_token_in_every_registered_repository(
    published, tmp_path, monkeypatch
):
    """
    Once the build started, the token is stored in every registered repository with the
    user's own login.
    """
    calls = run_cloud_store_command(published, tmp_path, monkeypatch)

    registered = published.hub_on(repository=published.notes_repository).repositories
    assert calls[1:] == [
        f"|secret set {PlanSiteSecret.TOKEN} {GitHubCommandLineOption.REPOSITORY} "
        f"{repository}|{TYPED_TOKEN}"
        for repository in registered
    ]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_cloud_session_s_store_command_stores_nothing_when_the_build_is_refused(
    published, tmp_path, monkeypatch
):
    """
    A token GitHub refuses to start the build with is stored nowhere.
    """
    calls = run_cloud_store_command(
        published, tmp_path, monkeypatch, workflow_run_status=1
    )

    assert len(calls) == 1


def test_a_failed_dispatch_run_is_linked_from_the_step_it_leaves_to_the_user(
    published,
):
    """
    The step left to the user carries the failed dispatch run that made it necessary.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
    )

    report = published.publication(runs=runs).publish()

    latest_run = pending_step(report, UserStep.STORE_TOKEN).latest_run
    assert latest_run == ListedRun(
        web_url="https://github.com/an-owner/a-repository/actions/runs/4004",
        identifier=4004,
        commit="4004" * 10,
        outcome=CheckOutcome.FAILURE,
        workflow_file_path=Path(DispatchWorkflow.location),
        created_at=datetime(2026, 10, 2, 10, tzinfo=UTC),
    )


def test_without_a_run_no_run_is_linked(published):
    """
    A step whose workflow has not run links no run.
    """
    report = published.publication(runs=published.runs_none()).publish()

    assert pending_step(report, UserStep.STORE_TOKEN).latest_run is None


def test_a_rendered_step_shows_the_command_and_then_the_browser_steps(published):
    """
    The command is set in a bash block, so it is copied whole, before the browser steps.
    """
    report = published.publication(runs=published.runs_none()).publish()
    pending = pending_step(report, UserStep.TURN_ON_PAGES)

    assert pending.render() == (
        f"- {pending.step}:\n"
        + textwrap.indent(CodeBlockLanguage.BASH.fenced(content=pending.line), "    ")
        + "\n  Or in the browser:\n"
        + "\n".join(
            f"    {number}. {step}"
            for number, step in enumerate(pending.browser_steps, start=1)
        )
    )


def test_a_rendered_step_without_a_command_says_so_before_the_browser_steps(published):
    """A rendered step without a command says so before the browser steps."""
    report = published.publication(runs=published.runs_none()).publish()
    pending = pending_step(report, UserStep.CREATE_TOKEN)

    assert pending.render().startswith(
        f"- {pending.step}:\n  GitHub offers no command for this; in the browser:\n"
    )


def test_a_rendered_step_shows_its_warning_right_under_its_heading():
    """
    A warning is read before the command that would act on it.
    """
    pending = PendingStep(
        step=UserStep.GIVE_BUILD_READ_ACCESS,
        line="true",
        browser_steps=("Open a page.",),
        warning="Careful.",
    )

    assert pending.render().splitlines()[1] == f"    Warning: {pending.warning}"


def test_a_rendered_step_tells_the_failed_run_from_a_newer_one(published):
    """
    A failed run that a run still going on followed is not called the latest.
    """
    runs = runs_with_token(
        published,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_RETRIED,
        token=DatasetLocation.PLAN_SITE_TOKEN_STORED_BEFORE_FAILURE,
    )
    pending = pending_step(
        published.publication(runs=runs).publish(), UserStep.STORE_TOKEN
    )

    assert pending.render().splitlines()[1] == (
        f"  Latest run with a result, {CheckOutcome.FAILURE}: "
        f"{pending.latest_run.web_url}; {pending.newer_run.web_url} has not ended"
    )


def test_a_rendered_step_links_the_latest_run_that_made_it_necessary(published):
    """
    The rendered step links the page of the run that made it necessary.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_FAILED,
    )
    pending = pending_step(
        published.publication(runs=runs).publish(), UserStep.STORE_TOKEN
    )

    assert pending.render().splitlines()[1] == (
        f"  Latest run, {pending.latest_run.outcome}: {pending.latest_run.web_url}"
    )


# %% a refused push

REFUSED_NOTES_REPOSITORY = Repository(owner="an-owner", name="notes")
"""
The notes repository of a publication whose push was refused.
"""


@pytest.fixture
def scope_refused(publishing: Publishing) -> Publishing:
    """:return: A notes repository whose site repository refuses every push, as GitHub
    refuses a token without the ``workflow`` scope."""
    publishing.create(repository=publishing.site.repository)
    shutil.copy(
        DatasetLocation.WORKFLOW_SCOPE_REFUSING_HOOK,
        publishing.path_of(repository=publishing.site.repository)
        / "hooks"
        / "pre-receive",
    )
    return publishing


def refused_push(error_output: DatasetLocation) -> PublicationPushRefusedError:
    """
    :param error_output: What git printed refusing the push.
    :return: The error a publication raises for that refusal.
    """
    return PublicationPushRefusedError.from_push(
        push=GitCommandResult(
            arguments=(RemoteSubcommand.PUSH,),
            exit_status=1,
            output="",
            error_output=error_output.read_text(encoding="utf-8").strip(),
        ),
        notes_remote=RemoteName.ORIGIN,
        notes_repository=REFUSED_NOTES_REPOSITORY,
    )


def test_a_push_refused_for_the_workflow_scope_is_read_as_that_refusal(
    scope_refused,
):
    """
    The site repository's refusal stops publication with the refusal it reports.
    """
    with pytest.raises(PublicationPushRefusedError) as raised:
        scope_refused.publication(runs=scope_refused.runs_none()).publish()

    assert raised.value.refusal is PushRefusal.MISSING_WORKFLOW_SCOPE


def test_a_push_refused_for_the_workflow_scope_suggests_adding_the_scope(
    scope_refused,
):
    """
    The suggestion names the command that gives ``gh``'s login the scope.
    """
    with pytest.raises(PublicationPushRefusedError) as raised:
        scope_refused.publication(runs=scope_refused.runs_none()).publish()

    assert GitHubCommand.REFRESH_WORKFLOW_SCOPE in raised.value.suggest_correction()


def test_a_refused_push_ends_the_command_with_a_failed_git_command_s_exit_status(
    scope_refused,
):
    """
    Naming the fix keeps the status any failed git command ends with.
    """
    exit_status = scope_refused.publication(runs=scope_refused.runs_none()).run()

    assert exit_status == GitCommandFailed.exit_code


def test_a_push_without_a_credential_is_read_as_that_refusal():
    """
    Git's prompt for a username it cannot ask for means it has no credential.
    """
    refused = refused_push(DatasetLocation.PUSH_REFUSED_WITHOUT_CREDENTIAL)

    assert refused.refusal is PushRefusal.NO_CREDENTIAL


def test_a_push_without_a_credential_suggests_logging_gh_in():
    """
    Git is lent ``gh``'s login, so a missing credential means ``gh`` is logged out.
    """
    refused = refused_push(DatasetLocation.PUSH_REFUSED_WITHOUT_CREDENTIAL)

    assert GitHubCommand.LOG_IN in refused.suggest_correction()


def test_a_push_declined_for_a_reason_git_does_not_name_is_no_known_refusal():
    """
    A refusal is read only from the text that reports it.
    """
    assert refused_push(DatasetLocation.PUSH_DECLINED).refusal is None


def test_a_push_declined_for_a_reason_git_does_not_name_suggests_every_fix():
    """
    Without a known refusal, the user is given every fix to choose from.
    """
    correction = refused_push(DatasetLocation.PUSH_DECLINED).suggest_correction()

    assert [refusal.fix for refusal in PushRefusal if refusal.fix in correction] == [
        refusal.fix for refusal in PushRefusal
    ]


@pytest.mark.parametrize(
    "error_output",
    [DatasetLocation.PUSH_REFUSED_WITHOUT_CREDENTIAL, DatasetLocation.PUSH_DECLINED],
)
def test_a_refused_push_suggests_reaching_github_over_ssh(error_output):
    """
    Every refusal names the notes repository's SSH address, which publication then
    pushes every repository over.
    """
    correction = refused_push(error_output).suggest_correction()

    assert (
        REFUSED_NOTES_REPOSITORY.clone_url_under(root=GitHubAddress.SSH) in correction
    )


# %% the command line


@pytest.mark.parametrize("option", list(PublicationOption))
def test_the_command_takes_every_option_it_names(option):
    """
    The command accepts every option :class:`PublicationOption` names.
    """
    _, bound, _ = publication_app.parse_args([option, "a-value"])

    assert list(bound.arguments.values()) == ["a-value"]


# %% marking files viewed with the build's token


@dataclass(kw_only=True)
class UnsetUpClient(PullRequestOpeningClient):
    """
    Answers like :class:`PullRequestOpeningClient`, and every path it holds no
    recording for as missing.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        if path in self.responses or path in self.refusals:
            return super().attempt_get(path=path)
        self.calls.append(path)
        return GitHubResponse(body=None, failure=refusal_of(path, HTTPStatus.NOT_FOUND))


def published_marking_viewed(
    published: Publishing,
    *,
    is_repository_named: bool = True,
    reviews_schedule: CronExpression | None = None,
):
    """
    :param published: A notes repository published once, without marking files viewed.
    :param is_repository_named: Whether to name the repository of the pull requests.
    :param reviews_schedule: When to also mark the pull requests its owner reviews.
    :return: The report of publishing it again, also setting up marking files viewed.
    """
    runs = published.runs_none()
    client = UnsetUpClient(
        responses=runs.responses, opened=runs.opened, refusals=runs.refusals
    )
    return replace(
        published.publication(runs=client),
        mark_viewed_on=published.notes_repository if is_repository_named else None,
        reviews_schedule=reviews_schedule,
    ).publish()


def test_one_owner_s_build_and_marking_files_viewed_leave_one_pair_of_token_steps(
    published,
):
    """
    The plan site's own token steps are left out, and the mark-viewed part creates and
    stores the one token both jobs share.
    """
    report = published_marking_viewed(published)
    assert (
        [
            pending.step
            for pending in report.pending
            if pending.step in (UserStep.CREATE_TOKEN, UserStep.STORE_TOKEN)
        ],
        [
            (type(step), len(step.token.uses))
            for step in report.mark_viewed.user_steps
            if isinstance(step, TokenStep)
        ],
    ) == ([], [(CreateToken, 2), (StoreToken, 2)])


@pytest.mark.parametrize("is_repository_named", [True, False])
def test_the_pull_requests_the_owner_reviews_are_set_up_when_asked(
    published, is_repository_named: bool
):
    """
    The notes repository's workflow marks its owner's reviews on the schedule given.
    """
    schedule = CronExpression.parse(text="41 6 * * 1")
    report = published_marking_viewed(
        published, is_repository_named=is_repository_named, reviews_schedule=schedule
    )
    assert report.mark_viewed.reviews_schedule == schedule


def test_the_shared_token_is_stored_as_both_secrets(published):
    """The shared token is stored as both secrets."""
    report = published_marking_viewed(published)
    (command,) = [
        step.command for step in report.mark_viewed.user_steps if step.command
    ]
    assert all(
        f"gh secret set {secret}" in command
        for secret in (PlanSiteSecret.TOKEN, ReviewTriageSecret.VIEWER_TOKEN)
    )


def test_a_refused_step_of_marking_files_viewed_ends_with_the_incomplete_exit_status(
    published,
):
    """
    A step GitHub refused is not in place, though it leaves the user no step to take.
    """
    runs = published.runs(
        site_listing=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        notes_listing=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED,
    )
    repository = published.notes_repository
    secret_path = ReviewTriageSecret.VIEWER_TOKEN.path_on(repository=repository)
    client = UnsetUpClient(
        responses={
            **runs.responses,
            repository.actions_permissions_path: {"enabled": True},
            secret_path: {"name": ReviewTriageSecret.VIEWER_TOKEN},
        },
        refusals=runs.refusals,
    )
    publication = replace(published.publication(runs=client), mark_viewed_on=repository)

    assert publication.run() == 1


def test_marking_files_viewed_is_reported_after_the_plan_site(published):
    """Marking files viewed is reported after the plan site."""
    report = published_marking_viewed(published)
    assert report.render().endswith(report.mark_viewed_report)


def test_an_entry_that_names_no_repository_ends_marking_files_viewed(published):
    """
    The token the build shares has to be stored in every listed repository.
    """
    publication = replace(
        published.publication(runs=published.runs_none()),
        mark_viewed_on=published.notes_repository,
    )
    notes_details = RepositoryDetailsRead(repository=published.notes_repository).parse(
        body=json.loads(TextFile(path=DatasetLocation.REPOSITORY_PRIVATE).read())
    )

    with pytest.raises(MalformedHubEntryError):
        publication.set_up_mark_viewed(
            notes_details=notes_details,
            hub=PlanHub(registry=None, repositories=["oops"]),
            report=PublicationReport(site_url=published.site.site_url),
        )


# %% recommending the local site


def test_a_private_repository_gets_the_local_site_recommended(
    private_publishing: Publishing,
):
    """
    Publishing a private repository recommends serving the plan site locally.
    """
    report = private_publishing.publication(
        runs=private_runs(private_publishing)
    ).publish()

    assert report.recommendations == [LocalSiteRecommendation.text]


def test_public_repositories_get_no_recommendation(private_publishing: Publishing):
    """
    Publishing only public repositories recommends nothing.
    """
    runs = private_publishing.runs(
        site_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
        notes_listing=DatasetLocation.WORKFLOW_RUNS_NONE,
    )

    assert private_publishing.publication(runs=runs).publish().recommendations == []


def test_the_report_prints_its_recommendations(private_publishing: Publishing):
    """
    The printed report names each recommendation.
    """
    report = private_publishing.publication(
        runs=private_runs(private_publishing)
    ).publish()

    assert f"Recommended: {LocalSiteRecommendation.text}" in report.render()
