"""
Tests for opening an item's branch and draft pull request.
"""

from __future__ import annotations

import urllib.request
from http import HTTPStatus

import pytest
import yaml

from basstler.git.base_and_head import BaseAndHead
from basstler.environment import GitHubCredentialVariable
from basstler.git.branch import Branch
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.pull_request import NewPullRequest
from basstler.github.pull_request_record import PullRequestField
from basstler.github.repository import PullRequestReference, Repository
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.plan.item_bootstrap.exceptions import (
    BootstrapError,
    BranchAlreadyPublishedError,
    PlanNotWrittenError,
    PullRequestDetailsMissingError,
    PullRequestRefusedError,
    PullRequestUnconfirmedError,
    UnknownBaseBranchError,
    UnknownItemError,
)
from basstler.plan.item_bootstrap.opening import (
    GitHubPullRequestOpener,
    WorkOpener,
)
from basstler.plan.item_bootstrap.report import LandedRemoval
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server
from .bootstrap_scenario import (
    EXISTING_ITEM,
    NEW_BRANCH,
    PLAN_MANIFEST,
    PULL_REQUEST_NUMBER,
    SECOND_ITEM,
    SESSION_URL,
    AnswersEveryRequest,
    RecordingPullRequestOpener,
    RefusingPullRequestOpener,
    item_named,
    manifest_line,
    open_request,
    opened_item_fields,
    published_items,
    published_plan,
    update_request,
)

# %% opening the work


def test_opening_writes_the_branch_pull_request_and_session_onto_the_item(
    bootstrap_repository: ScratchRepository,
):
    """
    Opening writes the branch pull request and session onto the item.
    """
    opener = RecordingPullRequestOpener(number=143)

    result = WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=opener,
    )

    assert result.exit_code is PlanItemBootstrapExitCode.SUCCESS
    assert result.pull_request_number == 143
    manifest = published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    for written_key, value in (
        (ManifestKey.BRANCH, NEW_BRANCH),
        (ManifestKey.PULL_REQUEST_NUMBER, 143),
        (ManifestKey.SESSION, SESSION_URL),
        (ManifestKey.STATUS, ItemStatus.IN_PROGRESS.value),
    ):
        assert manifest_line(written_key, value) in manifest


def test_opening_asks_for_a_draft_pull_request_against_the_plans_repository(
    bootstrap_repository: ScratchRepository,
):
    """
    Opening asks for a draft pull request against the plans repository.
    """
    opener = RecordingPullRequestOpener()

    WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=opener,
    )

    assert len(opener.requests) == 1
    request = opener.requests[0]
    assert request.draft is True
    assert (
        request.branches.base.repository
        == PlanManifest(content=yaml.safe_load(PLAN_MANIFEST)).default_repository
    )
    assert request.branches.head.name == NEW_BRANCH
    assert request.branches.base.name == ScratchBranch.WORK


def test_opening_publishes_the_branch_to_the_repositorys_own_remote(
    bootstrap_repository: ScratchRepository,
):
    """
    Opening publishes the branch to the repositorys own remote.
    """
    WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=RecordingPullRequestOpener(),
    )

    published = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        str(bootstrap_repository.work_remote_path),
        NEW_BRANCH,
    )
    assert NEW_BRANCH in published.stdout


def test_opening_an_already_published_branch_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    Opening an already published branch is refused.
    """
    opener = RecordingPullRequestOpener()
    WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=opener,
    )

    with pytest.raises(BranchAlreadyPublishedError) as refusal:
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(),
            pull_request_opener=opener,
        )
    assert refusal.value.branch == NEW_BRANCH
    assert len(opener.requests) == 1


def test_opening_publishes_the_branch_where_a_tag_has_its_name(
    bootstrap_repository: ScratchRepository,
):
    """
    A tag and a branch may share a name, and only the branch is published.
    """
    bootstrap_repository.run_git(GitSubcommand.TAG, NEW_BRANCH)

    WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=RecordingPullRequestOpener(),
    )

    branch = bootstrap_repository.git.local_commit(branch=NEW_BRANCH)
    listed = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        str(bootstrap_repository.work_remote_path),
        f"*/{NEW_BRANCH}",
    )
    assert listed.stdout == f"{branch}\t{ReferenceNamespace.BRANCHES}/{NEW_BRANCH}\n"


@pytest.mark.parametrize("base", ["a-tag", f"{ScratchBranch.WORK}~0"])
def test_opening_from_a_base_that_is_no_branch_publishes_nothing(
    bootstrap_repository: ScratchRepository, base: str
):
    """
    A pull request can only be opened against a branch, so any other name of a commit is
    refused before the item's branch exists.
    """
    bootstrap_repository.run_git(GitSubcommand.TAG, "a-tag")
    remote_url = str(bootstrap_repository.work_remote_path)
    branches_before = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE, remote_url
    ).stdout

    with pytest.raises(UnknownBaseBranchError) as refusal:
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(base_branch=base),
            pull_request_opener=RecordingPullRequestOpener(),
        )

    assert refusal.value.base_branch == base
    assert bootstrap_repository.git.local_commit(branch=NEW_BRANCH) is None
    assert (
        bootstrap_repository.run_git(RemoteSubcommand.LIST_REMOTE, remote_url).stdout
        == branches_before
    )


def test_opening_an_unknown_item_is_refused_before_anything_is_created(
    bootstrap_repository: ScratchRepository,
):
    """
    Opening an unknown item is refused before anything is created.
    """
    opener = RecordingPullRequestOpener()

    with pytest.raises(UnknownItemError):
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(item_identifier="no-such-item"),
            pull_request_opener=opener,
        )

    assert opener.requests == []
    published = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        str(bootstrap_repository.work_remote_path),
    )
    assert NEW_BRANCH not in published.stdout


def test_opening_an_item_the_plan_cannot_record_is_refused_before_anything_is_created(
    repository_with_an_item_in_braces: ScratchRepository,
):
    """
    An item written in braces has no lines of its own to record the work on.
    """
    opener = RecordingPullRequestOpener()

    with pytest.raises(BootstrapError):
        WorkOpener(project_root=repository_with_an_item_in_braces.project_root).open(
            request=open_request(), pull_request_opener=opener
        )

    assert opener.requests == []
    published = repository_with_an_item_in_braces.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        repository_with_an_item_in_braces.work_remote_path.as_posix(),
    )
    assert NEW_BRANCH not in published.stdout


def test_a_refused_pull_request_leaves_the_manifest_untouched(
    bootstrap_repository: ScratchRepository,
):
    """
    A refused pull request leaves the manifest untouched.
    """
    with pytest.raises(PullRequestRefusedError):
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(),
            pull_request_opener=RefusingPullRequestOpener(),
        )

    assert published_plan(bootstrap_repository)[PlanDocument.MANIFEST] == PLAN_MANIFEST


def test_a_refused_pull_request_leaves_the_branch_it_already_published(
    bootstrap_repository: ScratchRepository,
):
    """
    A refused pull request leaves the branch it already published.
    """
    with pytest.raises(PullRequestRefusedError):
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(),
            pull_request_opener=RefusingPullRequestOpener(),
        )

    published = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        str(bootstrap_repository.work_remote_path),
        NEW_BRANCH,
    )
    assert NEW_BRANCH in published.stdout


def test_a_supplied_pull_request_number_is_recorded_without_creating_one(
    bootstrap_repository: ScratchRepository,
):
    """
    A supplied pull request number is recorded without creating one.
    """
    opener = RecordingPullRequestOpener()

    result = WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(pull_request_number=57),
        pull_request_opener=opener,
    )

    assert opener.requests == []
    assert result.pull_request_number == 57
    assert (
        manifest_line(ManifestKey.PULL_REQUEST_NUMBER, 57)
        in published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    )


def test_creating_a_pull_request_without_a_title_or_body_is_refused_before_publishing(
    bootstrap_repository: ScratchRepository,
):
    """
    Creating a pull request without a title or body is refused before publishing.
    """
    with pytest.raises(PullRequestDetailsMissingError):
        WorkOpener(project_root=bootstrap_repository.project_root).open(
            request=open_request(pull_request_title=None, pull_request_body=None),
            pull_request_opener=RecordingPullRequestOpener(),
        )

    published = bootstrap_repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        GitOption.HEADS,
        str(bootstrap_repository.work_remote_path),
    )
    assert NEW_BRANCH not in published.stdout


def test_a_supplied_pull_request_number_adopts_the_branch_its_caller_published(
    bootstrap_repository: ScratchRepository,
):
    """
    A supplied pull request number adopts the branch its caller published.
    """
    WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(),
        pull_request_opener=RecordingPullRequestOpener(number=99),
    )

    result = WorkOpener(project_root=bootstrap_repository.project_root).open(
        request=open_request(pull_request_number=57),
        pull_request_opener=RecordingPullRequestOpener(),
    )

    assert result.pull_request_number == 57


# %% creating the pull request on GitHub


def a_new_pull_request() -> NewPullRequest:
    """:return: A pull request to create from the new branch."""
    repository = Repository(owner="example-owner", name="example-repo")
    return NewPullRequest(
        branches=BaseAndHead(
            base=Branch(repository=repository, name=ScratchBranch.WORK),
            head=Branch(repository=repository, name=NEW_BRANCH),
        ),
        title="An item that has not been started",
        body="What it does.",
    )


def test_a_lost_connection_while_creating_a_pull_request_leaves_it_unconfirmed():
    """
    The branch is published and the pull request may exist, so the failure is not
    reported as a refusal.
    """
    with silent_server() as port_nothing_listens_on_afterwards:
        api_root = f"http://127.0.0.1:{port_nothing_listens_on_afterwards}"

    with pytest.raises(PullRequestUnconfirmedError):
        GitHubPullRequestOpener(api_root=api_root).open_pull_request(
            pull_request=a_new_pull_request()
        )


def test_creating_a_pull_request_waits_no_longer_than_the_network_timeout(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A request that sets no timeout of its own waits for ever.
    """
    github = AnswersEveryRequest(
        body={PullRequestField.NUMBER.key: PULL_REQUEST_NUMBER},
        status=HTTPStatus.CREATED,
    )
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", github.open)
    pull_request = a_new_pull_request()

    created = GitHubPullRequestOpener().open_pull_request(pull_request=pull_request)

    assert created == PullRequestReference(
        repository=pull_request.branches.base.repository, number=PULL_REQUEST_NUMBER
    )
    assert github.allowed_waits == [NETWORK_TIMEOUT.total_seconds()]


def test_a_pull_request_github_refuses_is_reported_as_refused(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The failure carries the reason GitHub gave.
    """
    reason = "No commits between the two branches"
    github = AnswersEveryRequest(
        body={"message": reason}, status=HTTPStatus.UNPROCESSABLE_ENTITY
    )
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", github.open)

    with pytest.raises(PullRequestRefusedError) as refusal:
        GitHubPullRequestOpener().open_pull_request(pull_request=a_new_pull_request())

    assert reason in refusal.value.detail


@pytest.mark.parametrize(
    ("token", "authorization"),
    [("example-token", "Bearer example-token"), ("", None)],
    ids=["a token in the environment", "no token in the environment"],
)
def test_creating_a_pull_request_sends_a_token_only_when_the_environment_has_one(
    monkeypatch: pytest.MonkeyPatch, token: str, authorization: str | None
):
    """
    With no token the request is still sent, for a proxy to authenticate.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.setenv(variable, token)
    github = AnswersEveryRequest(
        body={PullRequestField.NUMBER.key: PULL_REQUEST_NUMBER},
        status=HTTPStatus.CREATED,
    )
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", github.open)

    GitHubPullRequestOpener().open_pull_request(pull_request=a_new_pull_request())

    assert [request.get_header("Authorization") for request in github.requests] == [
        authorization
    ]


# %% opening an item whose dependency has just merged


def test_opening_an_item_whose_dependency_has_just_merged_records_the_work(
    repository_with_a_merged_dependency: ScratchRepository,
):
    """
    The save that records the work also records the merged dependency, so the item is
    published without it and the opening succeeds.
    """
    fields = opened_item_fields()

    result = WorkOpener(
        project_root=repository_with_a_merged_dependency.project_root
    ).open(
        request=open_request(),
        pull_request_opener=RecordingPullRequestOpener(
            number=fields[ManifestKey.PULL_REQUEST_NUMBER]
        ),
    )

    assert result.exit_code is PlanItemBootstrapExitCode.SUCCESS
    assert published_items(repository_with_a_merged_dependency) == {
        EXISTING_ITEM: {
            **item_named(PLAN_MANIFEST, EXISTING_ITEM),
            **{written_key.key: value for written_key, value in fields.items()},
        }
    }


def test_opening_an_item_again_that_has_just_merged_reports_it_removed(
    repository_with_a_merged_dependency: ScratchRepository,
):
    """
    Nothing on the item changes, so the save succeeds, and it drops the item.
    """
    item = PlanItem(content=item_named(PLAN_MANIFEST, SECOND_ITEM))
    repository_with_a_merged_dependency.run_git(
        RemoteSubcommand.PUSH,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{item.branch}",
    )

    report = WorkOpener(
        project_root=repository_with_a_merged_dependency.project_root
    ).open(
        request=open_request(
            item_identifier=SECOND_ITEM,
            branch=item.branch,
            session_url=item.content[ManifestKey.SESSION.key],
            pull_request_number=item.pull_request_number,
        )
    )

    assert report.removal is LandedRemoval.ITEM


def test_an_edit_of_an_item_that_has_just_merged_is_refused(
    repository_with_a_merged_dependency: ScratchRepository,
):
    """
    The save drops the merged item and the edit with it, which is reported.
    """
    with pytest.raises(PlanNotWrittenError):
        update_request(
            item_identifier=SECOND_ITEM,
            values_by_key={ManifestKey.NOTES: "what is left to do"},
        ).update(project_root=repository_with_a_merged_dependency.project_root)
