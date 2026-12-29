"""
Keeping the heads files were seen viewed at in the clone and on the personal notes.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.environment import EnvironmentFlag, GitHubActionsVariable
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.review_models import Author
from basstler.locations import ProjectLocation
from basstler.review_triage.locations import ReviewTriageNotesLocation
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.scratch_repository import ScratchRepository

from .conftest import SAMPLE_REPOSITORY

# %% a clone with personal notes


@pytest.fixture
def notes_repository() -> Repository:
    """
    :return: Another repository than the pull request's, which keeps the notes.
    """
    return Repository(owner="reviewer", name="notes")


@pytest.fixture
def clone(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A clone with a commit, outside of GitHub Actions.
    """
    monkeypatch.delenv(GitHubActionsVariable.ACTIONS, raising=False)
    scratch_repository.write(relative_path="module.py", content="")
    scratch_repository.commit_everything(message="Add a module")
    return scratch_repository


@pytest.fixture
def clone_with_notes(
    clone: ScratchRepository, notes_repository: Repository
) -> ScratchRepository:
    """
    :return: The clone, whose settings name the repository holding its notes branch.
    """
    clone.publish_notes_branch(files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "notes"})
    clone.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        notes_repository.clone_url,
    )
    clone.run_git(
        GitSubcommand.CONFIGURATION,
        clone.url_rewriting_key(replacement=clone.notes_remote_path.as_posix()),
        notes_repository.clone_url,
    )
    return clone


@pytest.fixture
def public_repositories(notes_repository: Repository) -> GitHubAttemptReader:
    """
    :return: GitHub saying anybody can read the pull request's repository and the notes.
    """
    return visibility_client(public=[SAMPLE_REPOSITORY, notes_repository])


@pytest.fixture
def viewer() -> Author:
    """
    :return: The account viewing files.
    """
    return Author(login="reviewer")


def checkpoints_of(
    clone: ScratchRepository, *, github: GitHubAttemptReader
) -> ViewedCheckpoints:
    """
    :param clone: The clone a triage runs in.
    :param github: What says who can read the repositories.
    :return: The checkpoints of a pull request.
    """
    return ViewedCheckpoints.from_clone(
        git=clone.git,
        pull_request=PullRequestReference(repository=SAMPLE_REPOSITORY, number=7),
        github=github,
    )


def head_of(clone: ScratchRepository) -> GitCommit:
    """
    :param clone: A clone.
    :return: The commit it has checked out.
    """
    return clone.git.commit_at(revision=UnresolvedRevision.head)


def published_checkpoints(
    clone: ScratchRepository, *, checkpoints: ViewedCheckpoints
) -> str | None:
    """
    :param clone: The clone of the notes.
    :param checkpoints: Checkpoints recorded in it.
    :return: The text of their file on the notes' remote, if there is one.
    """
    directory = PurePosixPath(ReviewTriageNotesLocation.VIEWED_CHECKPOINTS.as_posix())
    return clone.published_file(path=directory / checkpoints.file_path)


# %% on the personal notes


def test_another_clone_resumes_from_the_notes(
    clone_with_notes: ScratchRepository,
    public_repositories: GitHubAttemptReader,
    viewer: Author,
    tmp_path: Path,
):
    """
    A file seen viewed in one clone is known in a clone that saw nothing.
    """
    head = head_of(clone_with_notes)
    path = PurePosixPath("module.py")
    checkpoints_of(clone_with_notes, github=public_repositories).record(
        viewer=viewer, head_commit=head, paths=frozenset({path})
    )

    elsewhere = replace(
        checkpoints_of(clone_with_notes, github=public_repositories),
        clone_directory=tmp_path / "another-clone",
    )

    assert elsewhere.viewed_commits(viewer=viewer) == {path: head}


def test_a_record_keeps_what_another_session_recorded_meanwhile(
    clone_with_notes: ScratchRepository,
    public_repositories: GitHubAttemptReader,
    viewer: Author,
    tmp_path: Path,
):
    """
    Two sessions that started from the same notes both keep their files.
    """
    head = head_of(clone_with_notes)
    paths = [PurePosixPath("first.py"), PurePosixPath("second.py")]
    sessions = [
        replace(
            checkpoints_of(clone_with_notes, github=public_repositories),
            clone_directory=tmp_path / path.stem,
        )
        for path in paths
    ]
    for session, path in zip(sessions, paths, strict=True):
        session.record(viewer=viewer, head_commit=head, paths=frozenset({path}))

    later = checkpoints_of(clone_with_notes, github=public_repositories)

    assert later.viewed_commits(viewer=viewer) == dict.fromkeys(paths, head)


# %% in the clone only


def test_without_a_notes_branch_the_clone_keeps_them(
    clone: ScratchRepository, public_repositories: GitHubAttemptReader, viewer: Author
):
    """
    A clone without personal notes still resumes from what it recorded itself.
    """
    head = head_of(clone)
    path = PurePosixPath("module.py")
    checkpoints_of(clone, github=public_repositories).record(
        viewer=viewer, head_commit=head, paths=frozenset({path})
    )

    later = checkpoints_of(clone, github=public_repositories)

    assert later.notes is None
    assert later.viewed_commits(viewer=viewer) == {path: head}


def test_a_private_repositorys_files_are_not_named_in_public_notes(
    clone_with_notes: ScratchRepository, notes_repository: Repository, viewer: Author
):
    """
    Notes that more people can read than the repository never name its files.
    """
    checkpoints = checkpoints_of(
        clone_with_notes,
        github=visibility_client(
            public=[notes_repository], private=[SAMPLE_REPOSITORY]
        ),
    )
    checkpoints.record(
        viewer=viewer,
        head_commit=head_of(clone_with_notes),
        paths=frozenset({PurePosixPath("module.py")}),
    )

    assert published_checkpoints(clone_with_notes, checkpoints=checkpoints) is None


def test_an_actions_run_leaves_the_notes_alone(
    clone_with_notes: ScratchRepository,
    public_repositories: GitHubAttemptReader,
    viewer: Author,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A workflow's token is not expected to push the notes, so nothing is recorded there.
    """
    monkeypatch.setenv(GitHubActionsVariable.ACTIONS, EnvironmentFlag.TRUE)
    checkpoints = checkpoints_of(clone_with_notes, github=public_repositories)
    checkpoints.record(
        viewer=viewer,
        head_commit=head_of(clone_with_notes),
        paths=frozenset({PurePosixPath("module.py")}),
    )

    assert published_checkpoints(clone_with_notes, checkpoints=checkpoints) is None
