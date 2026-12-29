"""
Tests for personal_notes/progress_notes.py: deleting the progress notes of finished pull
requests.
"""

from __future__ import annotations

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import FileSuffix

import json
from pathlib import Path

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.github.repository_access import GitHubRepository
from basstler.personal_notes.progress_notes import (
    BranchPullRequests,
    NoGitHubCredentialError,
    ProgressNotesDirectory,
    ProgressNotesPruning,
    UnreadableRemoteError,
)

from basstler_testing.constants.notes import ProgressBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

PULL_REQUESTS = json.loads(
    DatasetLocation.PULL_REQUESTS_BY_BRANCH.read_text(encoding="utf-8")
)
"""
Pull requests of ``owner/repo``: one branch open, one merged, one reopened after a
closed attempt, and two from elsewhere.
"""

REPOSITORY = Repository.parse(text="owner/repo")
"""
The repository the recorded pull requests belong to.
"""


def branch_pull_requests() -> BranchPullRequests:
    """
    :return: The recorded pull requests, grouped by branch.
    """
    return BranchPullRequests.from_pull_requests(
        pull_requests=PULL_REQUESTS, repository=REPOSITORY
    )


def progress_directory(tmp_path: Path, *branches: str) -> ProgressNotesDirectory:
    """
    :return: A directory holding one progress-notes file per branch.
    """
    for branch in branches:
        file = tmp_path / f"{branch}{FileSuffix.MARKDOWN}"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("- Next: a step.\n", encoding="utf-8")
    return ProgressNotesDirectory(path=tmp_path)


# %% grouping pull requests by branch


def test_a_branch_with_any_open_pull_request_is_open():
    """
    A branch with any open pull request is open.
    """
    assert branch_pull_requests().open_branches == {
        ProgressBranch.OPEN,
        ProgressBranch.REOPENED,
    }


def test_a_branch_whose_pull_requests_all_closed_is_finished():
    """
    A branch whose pull requests all closed is finished.
    """
    assert branch_pull_requests().finished_branches == {ProgressBranch.MERGED}


def test_a_repository_named_in_another_letter_case_has_the_same_branches():
    """
    A repository named in another letter case has the same branches.
    """
    assert (
        BranchPullRequests.from_pull_requests(
            pull_requests=PULL_REQUESTS,
            repository=Repository.parse(text=REPOSITORY.full_name.upper()),
        )
        == branch_pull_requests()
    )


# %% pruning


def test_the_notes_of_a_finished_branch_are_removed(tmp_path):
    """
    The notes of a finished branch are removed.
    """
    directory = progress_directory(tmp_path, ProgressBranch.MERGED, ProgressBranch.OPEN)
    removed = directory.remove_finished(
        pull_requests=branch_pull_requests(), kept_branch="other"
    )
    assert removed == [ProgressBranch.MERGED]
    assert directory.branches() == [ProgressBranch.OPEN]


def test_the_notes_of_a_branch_with_no_pull_request_yet_stay(tmp_path):
    """
    The notes of a branch with no pull request yet stay.
    """
    directory = progress_directory(tmp_path, ProgressBranch.UNOPENED)
    removed = directory.remove_finished(
        pull_requests=branch_pull_requests(), kept_branch="other"
    )
    assert removed == []


def test_the_branch_being_saved_keeps_its_notes(tmp_path):
    """
    The branch being saved keeps its notes.
    """
    directory = progress_directory(tmp_path, ProgressBranch.MERGED)
    removed = directory.remove_finished(
        pull_requests=branch_pull_requests(), kept_branch=ProgressBranch.MERGED
    )
    assert removed == []


# %% pruning against the remote


@pytest.fixture
def checkout_with_remote(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A checkout whose ``origin`` names :data:`REPOSITORY` and holds the open, merged and
    reopened branches.
    """
    remote = initialize_bare_repository(
        scratch_repository.project_root.parent
        / REPOSITORY.owner
        / f"{REPOSITORY.name}.git"
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.ADD, RemoteName.ORIGIN, remote.as_uri()
    )
    for branch in (ProgressBranch.OPEN, ProgressBranch.MERGED, ProgressBranch.REOPENED):
        scratch_repository.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"{SymbolicReference.HEAD}:{branch}",
        )
    return scratch_repository


def pruning(
    checkout: ScratchRepository, directory: ProgressNotesDirectory
) -> ProgressNotesPruning:
    """
    :return: A prune of *directory* against *checkout*'s ``origin``, keeping the open
        branch.
    """
    return ProgressNotesPruning(
        directory=directory,
        git=GitCommandRunner(working_directory=checkout.project_root),
        remote="origin",
        kept_branch=ProgressBranch.OPEN,
    )


def without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Remove every GitHub credential from the environment.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.delenv(variable, raising=False)


def test_pruning_without_a_credential_removes_nothing(
    checkout_with_remote, tmp_path, monkeypatch
):
    """
    Pruning without a credential removes nothing.
    """
    without_credentials(monkeypatch)
    directory = progress_directory(tmp_path / "notes", ProgressBranch.MERGED)
    with pytest.raises(NoGitHubCredentialError):
        pruning(checkout_with_remote, directory).run()
    assert directory.branches() == [ProgressBranch.MERGED]


def test_pruning_against_an_unreadable_remote_removes_nothing(
    checkout_with_remote, tmp_path, monkeypatch
):
    """
    Pruning against an unreadable remote removes nothing.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, "token")
    checkout_with_remote.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        str(tmp_path / "gone"),
    )
    directory = progress_directory(tmp_path / "notes", ProgressBranch.MERGED)
    with pytest.raises(UnreadableRemoteError):
        pruning(checkout_with_remote, directory).run()
    assert directory.branches() == [ProgressBranch.MERGED]


def test_pruning_keeps_the_notes_of_a_branch_not_yet_pushed(
    checkout_with_remote, tmp_path, monkeypatch
):
    """
    Pruning keeps the notes of a branch not yet pushed.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, "token")
    monkeypatch.setattr(
        GitHubRepository, "all_pull_requests", lambda self: PULL_REQUESTS
    )
    directory = progress_directory(tmp_path / "notes", ProgressBranch.UNPUSHED)
    assert pruning(checkout_with_remote, directory).run() == []
    assert directory.branches() == [ProgressBranch.UNPUSHED]


def test_pruning_removes_the_finished_branches_notes(
    checkout_with_remote, tmp_path, monkeypatch
):
    """
    Pruning removes the finished branches notes.
    """
    without_credentials(monkeypatch)
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, "token")
    monkeypatch.setattr(
        GitHubRepository, "all_pull_requests", lambda self: PULL_REQUESTS
    )
    directory = progress_directory(
        tmp_path / "notes",
        ProgressBranch.OPEN,
        ProgressBranch.MERGED,
        ProgressBranch.REOPENED,
    )
    outcome = pruning(checkout_with_remote, directory).run()
    assert outcome == [ProgressBranch.MERGED]
    assert directory.branches() == sorted(
        [ProgressBranch.OPEN, ProgressBranch.REOPENED]
    )
