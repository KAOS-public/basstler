"""
Tests for the fork's own Action branch: installing it, sending a request on it and
collecting the answer, against a bare repository standing in for the fork.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

import basstler.upstream_reviews.action.__main__
import basstler.upstream_reviews.action.read
import basstler.upstream_reviews.mirror.__main__
from basstler.bash import LocatedProgram
from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.git.remote_branch import RemoteBranch
from basstler.git.environment import GitVariable
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.github.remote import GitHubRemote
from basstler.github.basstler_project import BasstlerWorkflowInput
from basstler.github.workflows import TriggerEvent
from basstler.github.client import GitHubReader
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.repository import Repository
from basstler.github.run_listing import RunListing
from basstler.locations import PackageLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.upstream_reviews.action.__main__ import (
    ActionCommand,
    ActionExitCode,
    main,
)
from basstler.upstream_reviews.action.branch import (
    AbandonedRequests,
    ActionBranch,
    ActionFile,
    ActionInstallation,
    BasstlerSource,
    InstallationState,
)
from basstler.upstream_reviews.action.exchange import ActionAnswer
from basstler.upstream_reviews.action.open_pull_requests import (
    OpenPullRequestsAnswer,
    OpenPullRequestsRequest,
    UpstreamPullRequests,
)
from basstler.upstream_reviews.action.read import ActionRead
from basstler.upstream_reviews.environment import UpstreamReviewsVariable
from basstler.upstream_reviews.exceptions import (
    ActionNotInstalled,
    ActionResultMissing,
    ActionRunFailed,
    ActionRunNotStarted,
)

from basstler_testing.constants.stack import RemoteName
from basstler_testing.plugin_manifest import PluginSource
from basstler_testing.release_workflow import plugin_release_branch, release_branch
from .test_command_line import (
    UPSTREAM,
    Example,
)

BRANCH_OR_TAG = "v9.9.9"
"""
The release the tests install.
"""

REQUEST_IDENTIFIER = "0123456789abcdef"
"""
The request every read here makes.
"""

OTHER_REQUEST_IDENTIFIER = "fedcba9876543210"
"""
A second request, made at the same time as the first.
"""

FORK = Repository(owner=Example.FORK_OWNER, name=Example.UPSTREAM_NAME)
"""
The fork the bare remote stands in for.
"""


def a_request(identifier: str = REQUEST_IDENTIFIER) -> OpenPullRequestsRequest:
    """:return: A request for the upstream's pull requests opened from the fork."""
    return OpenPullRequestsRequest(identifier=identifier, upstream=UPSTREAM, fork=FORK)


def an_answer(identifier: str = REQUEST_IDENTIFIER) -> OpenPullRequestsAnswer:
    """:return: The answer to the request with *identifier*, naming no pull request."""
    return OpenPullRequestsAnswer(
        request_identifier=identifier,
        upstream_pull_requests=UpstreamPullRequests(
            fork=FORK, pull_request_by_branch={}
        ),
    )


# %% the workflows


def test_the_caller_runs_the_release_it_names_on_pushes_of_a_request():
    """
    The caller calls the reusable workflow at the release, installs that release, and
    runs on pushes of a request branch.
    """
    workflow = ActionInstallation(branch_or_tag=BRANCH_OR_TAG).workflow

    assert (
        f"{BasstlerSource.REPOSITORY}/{BasstlerSource.REUSABLE_WORKFLOW}@{BRANCH_OR_TAG}"
        in workflow
    )
    assert (
        ActionInstallation.branch_or_tag_line.search(workflow)[
            BasstlerWorkflowInput.BRANCH_OR_TAG
        ]
        == BRANCH_OR_TAG
    )
    assert f'branches: ["{ActionBranch.REQUESTS}/**"]' in workflow


def test_concurrent_requests_are_never_queued_behind_or_cancelled_by_each_other():
    """
    A concurrency group keeps one pending run and cancels the rest, so neither the
    caller nor the reusable workflow may declare one.
    """
    reusable = (
        PackageLocation.SOURCE_TREE / BasstlerSource.REUSABLE_WORKFLOW
    ).read_text(encoding="utf-8")

    assert "concurrency" not in ActionInstallation(branch_or_tag=BRANCH_OR_TAG).workflow
    assert "concurrency" not in reusable


def test_the_caller_workflow_is_rendered_without_html_escaping():
    """
    A release name with HTML's special characters reaches the workflow as written.
    """
    workflow = ActionInstallation(branch_or_tag="tag&<name>").workflow

    assert (
        ActionInstallation.branch_or_tag_line.search(workflow)[
            BasstlerWorkflowInput.BRANCH_OR_TAG
        ]
        == "tag&<name>"
    )


def test_the_mirror_runs_the_release_it_names_on_pushes_of_a_refresh():
    """
    The mirror runs the release it names on pushes of a refresh.
    """
    workflow = ActionInstallation(branch_or_tag=BRANCH_OR_TAG).mirror_workflow

    assert (
        f"{BasstlerSource.REPOSITORY}/{BasstlerSource.MIRROR_REUSABLE_WORKFLOW}"
        f"@{BRANCH_OR_TAG}" in workflow
    )
    assert (
        ActionInstallation.branch_or_tag_line.search(workflow)[
            BasstlerWorkflowInput.BRANCH_OR_TAG
        ]
        == BRANCH_OR_TAG
    )
    assert f'branches: ["{ActionBranch.REFRESHES}/**"]' in workflow


def test_a_newer_refresh_of_a_pull_request_cancels_the_run_of_the_older_one():
    """
    Each fork pull request has its own refresh branch, so grouping runs by the pushed
    branch cancels only an older refresh of the same pull request.
    """
    workflow = ActionInstallation(branch_or_tag=BRANCH_OR_TAG).mirror_workflow

    assert "group: upstream-reviews-mirror-${{ github.ref }}" in workflow
    assert "cancel-in-progress: true" in workflow


def test_deleting_a_refresh_branch_starts_no_mirror_run():
    """
    The run deletes its own refresh branch, which is a push of that branch too.
    """
    workflow = ActionInstallation(branch_or_tag=BRANCH_OR_TAG).mirror_workflow

    assert "if: ${{ !github.event.deleted }}" in workflow


def test_the_mirror_passes_the_optional_upstream_read_token_on():
    """
    The mirror passes the optional upstream read token on.
    """
    workflow = ActionInstallation(branch_or_tag=BRANCH_OR_TAG).mirror_workflow

    assert (
        "upstream_read_token: ${{ secrets."
        f"{UpstreamReviewsVariable.UPSTREAM_READ_TOKEN}"
        " }}" in workflow
    )


def test_the_mirror_s_reusable_workflow_publishes_through_the_mirror_module():
    """
    The mirror s reusable workflow publishes through the mirror module.
    """
    reusable = (
        PackageLocation.SOURCE_TREE / BasstlerSource.MIRROR_REUSABLE_WORKFLOW
    ).read_text(encoding="utf-8")

    command_path = basstler.upstream_reviews.mirror.__main__.__package__
    assert f"python -m {command_path} publish" in reusable
    assert TriggerEvent.WORKFLOW_CALL in reusable
    assert (
        f"{UpstreamReviewsVariable.UPSTREAM_READ_TOKEN}: "
        "${{ secrets.upstream_read_token }}" in reusable
    )


def test_the_reusable_workflow_runs_this_module():
    """
    The reusable workflow runs this module.
    """
    reusable = (
        PackageLocation.SOURCE_TREE / BasstlerSource.REUSABLE_WORKFLOW
    ).read_text(encoding="utf-8")

    command_path = basstler.upstream_reviews.action.__main__.__package__
    assert f"python -m {command_path} {ActionCommand.RUN}" in reusable
    assert TriggerEvent.WORKFLOW_CALL in reusable


# %% the branch


@dataclass(frozen=True, kw_only=True)
class Fork:
    """
    A clone of a fork, and the bare repository standing in for it.
    """

    clone: Path
    """
    The clone of the fork.
    """

    remote: Path
    """
    The bare repository standing in for the fork on GitHub.
    """

    @property
    def branch(self) -> RemoteBranch[GitHubRemote]:
        """:return: The Action branch on the fork."""
        return RemoteBranch(
            repository=GitHubRemote(
                git=GitCommandRunner(working_directory=self.clone), location="origin"
            ),
            name=ActionBranch.NAME,
        )

    def files(self) -> dict[str, str]:
        """:return: Every file on the remote's Action branch, by path, without its
        final newline as the branch is written."""
        names = git(
            self.remote,
            GitSubcommand.LIST_TREE,
            GitOption.RECURSIVE,
            GitOption.NAME_ONLY,
            ActionBranch.NAME,
        ).split()
        return {
            name: git(self.remote, GitSubcommand.SHOW, f"{ActionBranch.NAME}:{name}")
            for name in names
        }

    def request_branch(
        self, *, identifier: str = REQUEST_IDENTIFIER
    ) -> RemoteBranch[GitHubRemote]:
        """:return: The branch of the request with *identifier*."""
        return RemoteBranch(
            repository=GitHubRemote(
                git=GitCommandRunner(working_directory=self.clone), location="origin"
            ),
            name=ActionBranch.name_request_branch(identifier=identifier),
        )

    def request_files(self, *, identifier: str = REQUEST_IDENTIFIER) -> dict[str, str]:
        """:return: Every file on the request's branch, by path."""
        branch = ActionBranch.name_request_branch(identifier=identifier)
        names = git(
            self.remote,
            GitSubcommand.LIST_TREE,
            GitOption.RECURSIVE,
            GitOption.NAME_ONLY,
            branch,
        ).split()
        return {
            name: git(self.remote, GitSubcommand.SHOW, f"{branch}:{name}")
            for name in names
        }

    def branches(self) -> list[str]:
        """:return: Every branch on the remote."""
        return git(
            self.remote,
            GitSubcommand.FOR_EACH_REFERENCE,
            GitOption.FORMAT.join_value(value="%(refname:short)"),
            ReferenceNamespace.BRANCHES,
        ).split()

    def answer(self, *, result: ActionAnswer) -> None:
        """
        Commit an answer onto its request's branch, as the run does.
        """
        self.request_branch(identifier=result.request_identifier).write(
            files={ActionFile.RESULT: result},
            message=ActionBranch.request_commit_message(
                subject="Answer", identifier=result.request_identifier
            ),
        )


def git(directory: Path, *arguments: str) -> str:
    """:return: What git printed in *directory*, stripped."""
    return subprocess.run(
        [LocatedProgram.GIT, *arguments],
        cwd=directory,
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.strip()


def test_installing_writes_only_the_workflows_and_readme_on_their_own_branch(fork):
    """
    Installing writes only the workflows and readme on their own branch.
    """
    installation = ActionInstallation(branch_or_tag=BRANCH_OR_TAG)

    assert installation.install(branch=fork.branch)

    assert fork.files() == installation.files
    assert (
        git(fork.remote, GitSubcommand.LIST_TREE, GitOption.NAME_ONLY, "main")
        == "project.txt"
    )
    assert (
        git(
            fork.remote, GitSubcommand.REVISION_LIST, GitOption.COUNT, ActionBranch.NAME
        )
        == "1"
    )


def test_installing_again_pushes_nothing(fork):
    """
    Installing again pushes nothing.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    tip = git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME)

    assert not ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(
        branch=fork.branch
    )
    assert git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME) == tip


def test_the_state_is_missing_then_current_then_stale(fork):
    """
    The state is missing then current then stale.
    """
    installation = ActionInstallation(branch_or_tag=BRANCH_OR_TAG)

    assert installation.state(branch=fork.branch) == (InstallationState.MISSING, None)
    installation.install(branch=fork.branch)
    assert installation.state(branch=fork.branch) == (
        InstallationState.CURRENT,
        BRANCH_OR_TAG,
    )
    assert ActionInstallation(branch_or_tag="v10.0.0").state(branch=fork.branch) == (
        InstallationState.STALE,
        BRANCH_OR_TAG,
    )


@pytest.mark.parametrize(
    ("release", "installed", "state"),
    [
        ("v7.0.9", "v7.0.25", InstallationState.NEWER),
        ("v7.0.25", "v7.0.9", InstallationState.STALE),
    ],
    ids=["the Action is newer", "the Action is older"],
)
def test_releases_differing_in_the_last_number_are_ordered_by_it(
    fork: Fork, release: str, installed: str, state: InstallationState
):
    """
    Compared as text, 9 would come after 25.
    """
    ActionInstallation(branch_or_tag=installed).install(branch=fork.branch)

    assert ActionInstallation(branch_or_tag=release).state(branch=fork.branch) == (
        state,
        installed,
    )


def test_the_install_command_writes_an_older_release_over_a_newer_action(fork: Fork):
    """
    Whoever runs the command names the release to run, also to go back to one.
    """
    older = ActionInstallation(branch_or_tag="v7.0.9")
    ActionInstallation(branch_or_tag="v7.0.25").install(branch=fork.branch)

    status = main(
        [
            "--project-root",
            str(fork.clone),
            ActionCommand.INSTALL,
            "--branch-or-tag",
            older.branch_or_tag,
        ]
    )

    assert (status, fork.files()) == (ActionExitCode.SUCCESS, older.files)


def test_a_branch_installed_before_the_mirror_is_stale_and_installing_adds_it(fork):
    """
    A branch installed before the mirror is stale and installing adds it.
    """
    installation = ActionInstallation(branch_or_tag=BRANCH_OR_TAG)
    without_mirror = {
        path: text
        for path, text in installation.files.items()
        if path is not ActionFile.MIRROR_WORKFLOW
    }
    fork.branch.write(
        files=without_mirror, message="Install the Action before the mirror"
    )

    assert installation.state(branch=fork.branch) == (
        InstallationState.STALE,
        BRANCH_OR_TAG,
    )
    assert installation.install(branch=fork.branch)
    assert fork.files() == installation.files


def test_a_request_leaves_the_action_branch_as_installed(fork):
    """
    A request leaves the action branch as installed.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    installed = git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME)

    ActionRead(branch=fork.branch, request=a_request()).send()

    assert (
        git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME) == installed
    )


def test_a_request_is_pushed_on_its_own_branch_beside_the_workflow(fork):
    """
    A request is pushed on its own branch beside the workflow.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)

    ActionRead(branch=fork.branch, request=a_request()).send()

    files = fork.request_files()
    sent = OpenPullRequestsRequest.from_json(data=json.loads(files[ActionFile.REQUEST]))
    assert sent == a_request()
    assert (
        files[ActionFile.WORKFLOW]
        == ActionInstallation(branch_or_tag=BRANCH_OR_TAG).workflow
    )


def test_a_request_to_a_fork_without_the_action_is_refused(fork):
    """
    A request to a fork without the action is refused.
    """
    with pytest.raises(ActionNotInstalled, match="install-upstream-reviews-action"):
        ActionRead(branch=fork.branch, request=a_request()).send()


def test_a_fork_that_cannot_be_reached_is_not_said_to_lack_the_action(fork):
    """
    A fork that cannot be reached is not said to lack the action.
    """
    git(
        fork.clone,
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        str(fork.clone / "unreachable"),
    )

    with pytest.raises(GitCommandFailed) as failure:
        ActionRead(branch=fork.branch, request=a_request()).send()

    assert failure.value.arguments[0] == RemoteSubcommand.LIST_REMOTE


def test_the_result_answering_the_request_is_collected(fork):
    """
    The result answering the request is collected.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    ActionRead(branch=fork.branch, request=a_request()).send()
    fork.answer(result=an_answer())

    result = ActionRead(branch=fork.branch, request=a_request()).wait(timeout=0)

    assert result == an_answer()


def test_collecting_a_result_leaves_its_branch_to_the_run_s_pruning(fork):
    """
    A cloud session's proxy refuses to delete a remote branch, so the session never
    tries; the run deletes the branch once it is abandoned.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    read = ActionRead(branch=fork.branch, request=a_request())
    read.send()
    fork.answer(result=an_answer())

    read.wait(timeout=0)

    assert read.request_branch.name in fork.branches()


def test_concurrent_requests_each_collect_their_own_result(fork):
    """
    Concurrent requests each collect their own result.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    reads = [
        ActionRead(branch=fork.branch, request=read)
        for read in (a_request(), a_request(OTHER_REQUEST_IDENTIFIER))
    ]
    for read in reads:
        read.send()
    for read in reversed(reads):
        fork.answer(result=an_answer(read.request.identifier))

    collected = [read.wait(timeout=0).request_identifier for read in reads]

    assert collected == [REQUEST_IDENTIFIER, OTHER_REQUEST_IDENTIFIER]


def sent_long_ago(fork: Fork, monkeypatch) -> ActionRead:
    """:return: A read whose request was pushed long before any read still waits."""
    monkeypatch.setenv(GitVariable.COMMITTER_DATE, "2000-01-01T00:00:00Z")
    read = ActionRead(branch=fork.branch, request=a_request(OTHER_REQUEST_IDENTIFIER))
    read.send()
    monkeypatch.delenv(GitVariable.COMMITTER_DATE)
    return read


def test_only_requests_older_than_the_longest_wait_are_deleted(fork, monkeypatch):
    """
    Only requests older than the longest wait are deleted.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    sent_long_ago(fork, monkeypatch)
    waiting_read = ActionRead(branch=fork.branch, request=a_request())
    waiting_read.send()

    AbandonedRequests(
        git=GitCommandRunner(working_directory=fork.clone), remote="origin"
    ).delete()

    assert set(fork.branches()) == {
        "main",
        ActionBranch.NAME,
        waiting_read.request_branch.name,
    }


def test_an_old_branch_basstler_did_not_make_is_never_deleted(fork, monkeypatch):
    """
    A branch a person made under the request branches' prefix carries no request trailer
    naming it, so pruning leaves it however old it is.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    monkeypatch.setenv(GitVariable.COMMITTER_DATE, "2000-01-01T00:00:00Z")
    handmade = fork.request_branch(identifier=OTHER_REQUEST_IDENTIFIER)
    handmade.write(files={"notes.md": "mine"}, message="My own notes")

    AbandonedRequests(
        git=GitCommandRunner(working_directory=fork.clone), remote="origin"
    ).delete()

    assert handmade.name in fork.branches()


def test_deleting_with_no_abandoned_requests_pushes_nothing(fork):
    """
    Deleting with no abandoned requests pushes nothing.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)

    assert (
        AbandonedRequests(
            git=GitCommandRunner(working_directory=fork.clone), remote="origin"
        ).delete()
        == []
    )


def test_a_result_answering_another_request_is_not_collected(fork):
    """
    A result answering another request is not collected.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    fork.answer(result=an_answer(OTHER_REQUEST_IDENTIFIER))

    with pytest.raises(ActionResultMissing) as raised:
        ActionRead(branch=fork.branch, request=a_request()).wait(timeout=0)

    assert f"{FORK.url}/actions" in str(raised.value)
    assert "disabled" in str(raised.value)


def test_a_result_left_on_the_action_branch_is_not_collected_for_a_new_request(fork):
    """
    A result left on the action branch is not collected for a new request.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    fork.branch.write(
        files={
            ActionFile.RESULT: OpenPullRequestsAnswer(
                request_identifier=OTHER_REQUEST_IDENTIFIER,
                upstream_pull_requests=UpstreamPullRequests(
                    fork=FORK, pull_request_by_branch={}
                ),
            )
        },
        message=ActionBranch.request_commit_message(
            subject="Answer", identifier=OTHER_REQUEST_IDENTIFIER
        ),
    )
    read = ActionRead(branch=fork.branch, request=a_request())
    read.send()

    with pytest.raises(ActionResultMissing):
        read.wait(timeout=0)


@dataclass(kw_only=True)
class ListedRuns(GitHubReader):
    """
    Answers the fork's run listing with the given runs.
    """

    runs: list[dict[str, Any]] | None
    """
    The listed runs, ``None`` to be refused as a credential without access is.
    """

    paths: list[str] = field(default_factory=list)
    """
    Every path asked for.
    """

    def get(self, *, path: str) -> Any:
        """:return: The listing."""
        self.paths.append(path)
        if self.runs is None:
            raise GitHubRequestFailed(
                status=HTTPStatus.FORBIDDEN,
                detail="",
                method="GET",
                path=path,
                credential_origin=CredentialProvider.CALLER,
            )
        return {"workflow_runs": self.runs}

    def get_pages(self, *, path: str) -> list[Any]:
        """:return: The listing, as its one page."""
        return [self.get(path=path)]


def run(commit: GitCommit, conclusion: str | None) -> dict[str, Any]:
    """:return: One listed run of the fork's workflow."""
    return {
        "id": 7,
        "head_sha": str(commit),
        "conclusion": conclusion,
        "html_url": FORK.workflow_run_url(run=7),
        "path": ActionFile.WORKFLOW,
        "created_at": "2026-11-08T00:00:00Z",
    }


def waiting(fork: Fork, runs: ListedRuns) -> tuple[ActionRead, GitCommit]:
    """:return: A read whose request was pushed, looking for its run at once."""
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    read = ActionRead(
        branch=fork.branch,
        request=a_request(),
        runs=runs,
        poll_interval=0,
        start_allowance=0,
    )
    return read, read.send()


def test_a_request_no_run_started_for_says_actions_are_disabled(fork):
    """
    A request no run started for says actions are disabled.
    """
    read, commit = waiting(
        fork, ListedRuns(runs=[run(GitCommit(object_hash="another-commit"), "success")])
    )

    with pytest.raises(ActionRunNotStarted, match=f"{FORK.url}/actions"):
        read.wait(timeout=60, commit=commit)


@dataclass(kw_only=True)
class SteppedClock:
    """
    Stands in for the ``time`` module: sleeping advances it, so a wait takes no real
    time.
    """

    now: float = 0.0
    """
    The seconds passed since the wait began.
    """

    def monotonic(self) -> float:
        """:return: The seconds passed."""
        return self.now

    def sleep(self, seconds: float, /) -> None:
        """
        Advance the clock instead of waiting.

        :param seconds: How long the wait would sleep.
        """
        self.now += seconds


def test_a_request_no_run_started_for_is_given_up_on_after_twenty_seconds(
    fork, monkeypatch
):
    """
    A request no run started for is given up on after twenty seconds.
    """
    monkeypatch.setattr(basstler.upstream_reviews.action.read, "time", SteppedClock())
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    read = ActionRead(branch=fork.branch, request=a_request(), runs=ListedRuns(runs=[]))

    with pytest.raises(ActionRunNotStarted) as raised:
        read.wait(timeout=480, commit=read.send())

    assert raised.value.waited == 20


def test_the_runs_are_listed_on_the_request_s_branch_alone(fork):
    """
    Looking for a request's run lists the fork's runs on the request's branch only.
    """
    runs = ListedRuns(runs=[])
    read, commit = waiting(fork, runs)

    with pytest.raises(ActionRunNotStarted):
        read.wait(timeout=60, commit=commit)

    request_branch = ActionBranch.name_request_branch(identifier=REQUEST_IDENTIFIER)
    assert runs.paths == [
        RunListing.path(branch=Branch(repository=FORK, name=request_branch))
    ]


def test_a_run_that_failed_without_a_result_is_reported_with_its_page(fork):
    """
    A run that failed without a result is reported with its page.
    """
    runs = ListedRuns(runs=[])
    read, commit = waiting(fork, runs)
    runs.runs = [run(commit, "failure")]

    with pytest.raises(ActionRunFailed, match="actions/runs/7"):
        read.wait(timeout=60, commit=commit)


@dataclass(kw_only=True)
class RunsAnsweringOnceListed(ListedRuns):
    """
    Commits the run's result as soon as its run is looked for.
    """

    fork: Fork
    """
    The fork the result is committed on.
    """

    def get(self, *, path: str) -> Any:
        """:return: The listing."""
        self.fork.answer(result=an_answer())
        return super().get(path=path)


def test_a_result_that_arrives_during_the_wait_is_collected(fork):
    """
    A result that is not there at the first look is collected at a later one, with the
    real clock.
    """
    runs = RunsAnsweringOnceListed(runs=[], fork=fork)
    read, commit = waiting(fork, runs)
    runs.runs = [run(commit, None)]

    assert read.wait(timeout=60, commit=commit) == an_answer()


def test_a_run_still_going_is_waited_for(fork):
    """
    A run still going is waited for.
    """
    runs = ListedRuns(runs=[])
    read, commit = waiting(fork, runs)
    runs.runs = [run(commit, None)]

    with pytest.raises(ActionResultMissing):
        read.wait(timeout=0, commit=commit)


def test_runs_that_cannot_be_listed_leave_the_wait_to_the_result(fork):
    """
    Runs that cannot be listed leave the wait to the result.
    """
    read, commit = waiting(fork, ListedRuns(runs=None))

    with pytest.raises(ActionResultMissing):
        read.wait(timeout=0, commit=commit)


def test_a_result_is_collected_even_if_its_run_failed_afterwards(fork):
    """
    A result is collected even if its run failed afterwards.
    """
    runs = ListedRuns(runs=[])
    read, commit = waiting(fork, runs)
    runs.runs = [run(commit, "failure")]
    fork.answer(result=an_answer())

    assert read.wait(timeout=60, commit=commit).request_identifier == REQUEST_IDENTIFIER


def test_the_fork_is_named_by_its_remote(fork):
    """
    The fork is named by its remote.
    """
    assert fork.branch.repository.github_repository == FORK


def test_status_prints_the_state_and_the_installed_release(fork, capsys):
    """
    Status prints the state and the installed release.
    """
    arguments = [
        "--project-root",
        str(fork.clone),
        "status",
        "--branch-or-tag",
        BRANCH_OR_TAG,
    ]
    main(arguments)
    main(
        ["--project-root", str(fork.clone), "install", "--branch-or-tag", BRANCH_OR_TAG]
    )
    capsys.readouterr()

    main(arguments)
    main(["--project-root", str(fork.clone), "status", "--branch-or-tag", "v10.0.0"])

    assert capsys.readouterr().out.split("\n")[:2] == [
        f"{InstallationState.CURRENT} {BRANCH_OR_TAG}",
        f"{InstallationState.STALE} {BRANCH_OR_TAG}",
    ]


def test_status_fails_where_the_fork_cannot_be_read(fork):
    """
    The setup check tells a fork it could not read from one without the Action by it.
    """
    git(
        fork.clone,
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        (fork.remote.parent / "gone").as_uri(),
    )

    status = main(
        [
            "--project-root",
            str(fork.clone),
            ActionCommand.STATUS,
            "--branch-or-tag",
            BRANCH_OR_TAG,
        ]
    )

    assert status == ActionExitCode.GIT_COMMAND_FAILED


# %% where the plugin is released from


def test_the_marketplace_serves_the_plugin_from_the_plugin_release_branch():
    """
    The marketplace serves the plugin from the branch the release moves the plugin to.
    """
    source = PluginSource.from_this_marketplace()

    assert source == PluginSource(
        repository=BasstlerSource.REPOSITORY, ref=plugin_release_branch()
    )


def test_the_latest_release_is_read_from_the_release_branch():
    """
    The latest release is read from the branch the release moves to its tag.
    """
    assert BasstlerSource.LATEST_RELEASE == release_branch()


# %% the network limit of each command


def runner_each_command_uses(
    monkeypatch, tmp_path, *arguments: str
) -> GitCommandRunner:
    """
    :return: The runner ``main`` hands to the action's classes for these arguments.
    """
    runners: list[GitCommandRunner] = []

    class RecordingRun:
        """
        Stand in for :class:`ActionRun`, recording the runner it is given.
        """

        def __init__(self, request_file, git, remote):
            runners.append(git)

        def publish_answer(self) -> None:
            return None

    class RecordingAbandoned:
        """
        Stand in for :class:`AbandonedRequests`, deleting nothing.
        """

        def __init__(self, git, remote):
            return None

        def delete(self) -> None:
            return None

    class RecordingBranch:
        """
        Stand in for :class:`RemoteBranch`, recording its remote's runner.
        """

        def __init__(self, repository, name):
            runners.append(repository.git)

    class RecordingInstallation:
        """
        Stand in for :class:`ActionInstallation`, always current.
        """

        def __init__(self, branch_or_tag):
            return None

        def state(self, *, branch):
            return "current", None

    action = basstler.upstream_reviews.action.__main__
    monkeypatch.setattr(action, "ActionRun", RecordingRun)
    monkeypatch.setattr(action, "AbandonedRequests", RecordingAbandoned)
    monkeypatch.setattr(action, "RemoteBranch", RecordingBranch)
    monkeypatch.setattr(action, "ActionInstallation", RecordingInstallation)

    main(["--project-root", str(tmp_path), *arguments])

    return runners[0]


def test_the_run_on_the_actions_runner_has_no_network_limit(monkeypatch, tmp_path):
    """
    The run on the actions runner has no network limit.
    """
    runner = runner_each_command_uses(monkeypatch, tmp_path, ActionCommand.RUN)

    assert runner.silence_limit is None


def test_the_status_a_hook_prints_has_the_network_limit(monkeypatch, tmp_path):
    """
    The status a hook prints has the network limit.
    """
    runner = runner_each_command_uses(
        monkeypatch, tmp_path, ActionCommand.STATUS, "--branch-or-tag", "v10.0.0"
    )

    assert runner.silence_limit == NETWORK_TIMEOUT
