"""
Tests for opening an item's branch and draft pull request.
"""

from __future__ import annotations

import urllib.request
from http import HTTPStatus
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from basstler.environment import GitHubCredentialVariable
from basstler.git.branch import Branch
from basstler.github.pull_request import NewPullRequest
from basstler.github.pull_request_record import PullRequestField
from basstler.github.repository import PullRequestReference, Repository
from basstler.network_timeout import NETWORK_TIMEOUT
import basstler.github
from basstler.locations import BasstlerVariable
from basstler.plan.item_bootstrap.exceptions import (
    BranchAlreadyPublishedError,
    PullRequestDetailsMissingError,
    PullRequestRefusedError,
    PullRequestUnconfirmedError,
    UnknownItemError,
    PlanNotWrittenError,
)
from basstler.plan.item_bootstrap.opening import (
    GitHubPullRequestOpener,
    WorkOpener,
)
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanManifest,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import PullRequestStubVariable
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.concurrent_edits import read_version, set_item_fields
from basstler_testing.recorded_pull_requests import MERGED
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server
from .bootstrap_scenario import (
    EXISTING_ITEM,
    NEW_BRANCH,
    PLAN_IDENTIFIER,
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
        request.base.repository
        == PlanManifest(content=yaml.safe_load(PLAN_MANIFEST)).default_repository
    )
    assert request.head.name == NEW_BRANCH
    assert request.base.name == ScratchBranch.WORK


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
        "ls-remote",
        "--heads",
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
        "ls-remote", "--heads", str(bootstrap_repository.work_remote_path)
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
        "ls-remote",
        "--heads",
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
        "ls-remote", "--heads", str(bootstrap_repository.work_remote_path)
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
        base=Branch(repository=repository, name=ScratchBranch.WORK),
        head=Branch(repository=repository, name=NEW_BRANCH),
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
        repository=pull_request.base.repository, number=PULL_REQUEST_NUMBER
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


@pytest.fixture
def repository_with_a_merged_dependency(
    bootstrap_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ScratchRepository:
    """
    :return: A scratch repository whose plan has :data:`EXISTING_ITEM` depend on
        :data:`SECOND_ITEM`, whose pull request GitHub reports merged and the plan still
        records in progress.
    """
    bootstrap_repository.update_notes_branch_file(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        ),
        content=set_item_fields(
            read_version(), EXISTING_ITEM, {ManifestKey.DEPENDS_ON: [SECOND_ITEM]}
        ).manifest_text,
    )
    bootstrap_repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    repository = PlanManifest(content=yaml.safe_load(PLAN_MANIFEST)).default_repository
    number = item_named(PLAN_MANIFEST, SECOND_ITEM)[ManifestKey.PULL_REQUEST_NUMBER.key]
    recording = tmp_path / "merged-dependency.json"
    TextFile(path=recording).write(
        text=json.dumps(
            {str(repository): {str(number): asdict(MERGED)}},
            default=datetime.isoformat,
        )
    )
    monkeypatch.setenv(PullRequestStubVariable.RECORDING, recording.as_posix())
    monkeypatch.setenv(
        BasstlerVariable.PLUGIN_ROOT, bootstrap_repository.plugin_root.as_posix()
    )
    return bootstrap_repository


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
