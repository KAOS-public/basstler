"""
Tests for :mod:`basstler.setup.notes_checks`: what the notes branch holds.
"""

from __future__ import annotations

import dataclasses
import tomllib
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from basstler.credential_redaction import CredentialRedaction
from basstler.git.commands import (
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
    GitCommandTimedOut,
)
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.github.repository import MalformedRepositoryError
from basstler.github.stack_configuration import StackSetting
from basstler.locations import ProjectLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.setup.notes_checks import (
    NotesBranchCheck,
    NotesFileCheck,
    StackUpstreamCheck,
    UpstreamReviewsActionCheck,
)
from basstler.setup.report import CheckResult, CheckStatus
from basstler.shared_read import SharedRead
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.upstream_reviews.action.branch import ActionInstallation
from basstler.upstream_reviews.session_start_steps import UpstreamReviewsActionUpdate

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.stack import RemoteName
from basstler_testing.lost_git_object import lose_file
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

from basstler_testing.inspected_clone import clone_of

UPSTREAM_CONFIGURATION = f'{StackSetting.UPSTREAM_REPOSITORY} = "someone/project"\n'
"""
A ``stack.toml`` naming the upstream.
"""


def use_empty_notes_remote(repository: ScratchRepository) -> Path:
    """
    Point the notes at a remote without a notes branch.

    :param repository: The repository to change.
    :return: The remote.
    """
    empty = initialize_bare_repository(repository.project_root.parent / "empty.git")
    repository.resolve_notes_remote_to(remote=empty)
    return empty


def track_fork(repository: ScratchRepository) -> None:
    """
    Make the current branch track a remote that has the notes branch.

    :param repository: The repository to change.
    """
    repository.add_remote(name=RemoteName.MINE, url=str(repository.notes_remote_path))
    repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.SET_UPSTREAM,
        RemoteName.MINE,
        ScratchBranch.WORK,
    )


# %% what the notes branch holds


def test_the_notes_are_found_on_their_remote(notes_repository: ScratchRepository):
    """
    Both rows say where.
    """
    clone = clone_of(notes_repository)

    assert (
        NotesBranchCheck().result(clone=clone),
        NotesFileCheck().result(clone=clone),
    ) == (
        CheckResult(
            status=CheckStatus.OK,
            detail=f"'{ScratchBranch.PERSONAL_NOTES}' found on "
            f"'{notes_repository.notes_remote_path}'",
        ),
        CheckResult(
            status=CheckStatus.OK,
            detail=f"'{PersonalNotesSetting.PATH.default}' exists on "
            f"'{ScratchBranch.PERSONAL_NOTES}'",
        ),
    )


def test_every_check_of_the_branch_shares_one_fetch(
    notes_repository: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    However many rows the notes answer.
    """
    clone = clone_of(notes_repository)
    for check in (NotesBranchCheck(), NotesFileCheck(), StackUpstreamCheck()):
        check.result(clone=clone)

    assert [
        call[0] for call in git_calls if call[0] in frozenset(RemoteSubcommand)
    ] == [RemoteSubcommand.FETCH]


def test_notes_fetched_just_before_are_not_fetched_again(
    notes_repository: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    The rows are the same as after a fetch.
    """
    fetched = NotesBranchCheck().result(clone=clone_of(notes_repository))
    git_calls.clear()

    result = NotesBranchCheck().result(
        clone=clone_of(notes_repository, has_fetched_notes=True)
    )

    assert result == fetched
    assert not {call[0] for call in git_calls} & set(RemoteSubcommand)


def test_notes_fetched_some_time_ago_are_fetched_again(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The clone holds notes, and nobody says they are the latest.
    """
    assert (
        StackUpstreamCheck().result(clone=clone_of(notes_repository)).status
        is CheckStatus.INFORMATIONAL
    )
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=UPSTREAM_CONFIGURATION,
    )
    monkeypatch.setattr(SharedRead, "answers", {})

    result = StackUpstreamCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.OK


def test_every_check_reads_the_notes_of_one_commit(
    notes_repository: ScratchRepository,
):
    """
    Another process fetches newer notes between two checks.
    """
    clone = clone_of(notes_repository)
    NotesBranchCheck().result(clone=clone)
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=UPSTREAM_CONFIGURATION,
    )
    clone.fetched_notes().branch.fetch()

    result = StackUpstreamCheck().result(clone=clone)

    assert result.status is CheckStatus.INFORMATIONAL


def test_the_fetch_stops_at_the_network_timeout(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A remote that never answers cannot hold the report.
    """
    timeouts: list[timedelta | None] = []
    attempt = GitCommandRunner.attempt

    def record(
        runner: GitCommandRunner, *arguments: str, **options: Any
    ) -> GitCommandResult:
        """
        Note how long a remote command may run, and run it.
        """
        if arguments[0] in frozenset(RemoteSubcommand):
            timeouts.append(runner.silence_limit)
        return attempt(runner, *arguments, **options)

    monkeypatch.setattr(GitCommandRunner, "attempt", record)

    NotesBranchCheck().result(clone=clone_of(notes_repository))

    assert timeouts == [NETWORK_TIMEOUT]


def test_notes_nothing_fetched_are_fetched_whatever_is_claimed(
    notes_repository: ScratchRepository,
):
    """
    A session start run by hand in a fresh clone holds no notes yet.
    """
    assert not notes_repository.git.commit_or_none(
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES)
    )

    result = NotesBranchCheck().result(
        clone=clone_of(notes_repository, has_fetched_notes=True)
    )

    assert result.status is CheckStatus.OK


def test_the_upstream_remote_that_served_the_notes_is_named(
    notes_repository: ScratchRepository,
):
    """
    The configured remote has no notes branch.
    """
    use_empty_notes_remote(notes_repository)
    track_fork(notes_repository)

    result = NotesBranchCheck().result(clone=clone_of(notes_repository))

    assert result.detail == f"'{ScratchBranch.PERSONAL_NOTES}' found on 'mine'"


def test_a_branch_no_remote_has_needs_setup(notes_repository: ScratchRepository):
    """
    Every remote asked is named, and the file is not looked for.
    """
    empty = use_empty_notes_remote(notes_repository)
    clone = clone_of(notes_repository)

    branch = NotesBranchCheck().result(clone=clone)
    file = NotesFileCheck().result(clone=clone)

    assert (branch.status, file.status) == (CheckStatus.NEEDS_SETUP,) * 2
    assert f"on any of: {empty} - " in branch.detail
    assert file.detail.startswith("not checked - the branch that would hold it")


def test_a_remote_name_the_clone_lacks_has_no_branch(
    notes_repository: ScratchRepository,
):
    """
    A clone without any remote is one nobody set up, not one that cannot be read.
    """
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )

    result = NotesBranchCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.NEEDS_SETUP
    assert f"on any of: {PersonalNotesSetting.REMOTE.default} - " in result.detail


def test_a_second_remote_that_cannot_be_read_leaves_the_branch_unknown(
    notes_repository: ScratchRepository,
):
    """
    The first remote answers that it has none.
    """
    use_empty_notes_remote(notes_repository)
    track_fork(notes_repository)
    notes_repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.MINE,
        str(notes_repository.project_root / "gone.git"),
    )

    with pytest.raises(GitCommandFailed):
        NotesBranchCheck().result(clone=clone_of(notes_repository))


@pytest.mark.parametrize(
    ("has_notes_branch", "status"),
    [(True, CheckStatus.OK), (False, CheckStatus.NEEDS_SETUP)],
)
def test_the_remote_is_shown_redacted(
    has_notes_branch: bool, status: CheckStatus, notes_repository: ScratchRepository
):
    """
    Whether or not it has the notes branch.
    """
    host_and_path = "host.invalid/someone/notes.git"
    if not has_notes_branch:
        notes_repository.notes_remote_path = use_empty_notes_remote(notes_repository)
    notes_repository.serve_notes_remote_as(
        clone_url=f"https://invented-value@{host_and_path}"
    )

    result = NotesBranchCheck().result(clone=clone_of(notes_repository))

    replacement = CredentialRedaction(known_credentials=()).replacement
    assert result.status is status
    assert f"https://{replacement}@{host_and_path}" in result.detail
    assert "invented-value" not in result.detail


def lose_the_remote(repository: ScratchRepository) -> None:
    """
    Point the notes at a repository that is not there.
    """
    repository.resolve_notes_remote_to(remote=repository.project_root / "gone.git")


def lock_the_notes(repository: ScratchRepository) -> None:
    """
    Keep the clone from storing what it fetches.
    """
    repository.lock_reference(reference=FetchedBranchReference.PERSONAL_NOTES)


def test_no_upstream_needs_setup_where_the_caller_needs_one(
    notes_repository: ScratchRepository,
):
    """
    Such as ``/upstream-reviews``.
    """
    clone = dataclasses.replace(clone_of(notes_repository), requires_upstream=True)

    assert StackUpstreamCheck().result(clone=clone).status is CheckStatus.NEEDS_SETUP


@pytest.mark.parametrize("break_fetch", [lose_the_remote, lock_the_notes])
def test_notes_that_cannot_be_fetched_are_not_said_to_be_missing(
    break_fetch: Callable[[ScratchRepository], None],
    notes_repository: ScratchRepository,
):
    """
    The remote does not answer, or has the branch and the clone cannot take it.
    """
    break_fetch(notes_repository)
    clone = clone_of(notes_repository)

    for check in (NotesBranchCheck(), NotesFileCheck(), StackUpstreamCheck()):
        with pytest.raises(GitCommandFailed):
            check.result(clone=clone)


def test_a_remote_that_hangs_is_waited_for_once(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    One that did not answer the fetch is not asked again what it has.
    """
    asked: list[str] = []

    def time_out(runner: GitCommandRunner, *arguments: str) -> GitCommandResult:
        """
        Answer every remote command as one stopped at the network timeout.
        """
        asked.append(arguments[0])
        return GitCommandResult(
            arguments=arguments, exit_status=-1, output="", error_output="no answer"
        )

    attempt = GitCommandRunner.attempt
    monkeypatch.setattr(
        GitCommandRunner,
        "attempt",
        lambda runner, *arguments, **options: (
            time_out(runner, *arguments)
            if arguments[0] in frozenset(RemoteSubcommand)
            else attempt(runner, *arguments, **options)
        ),
    )

    with pytest.raises(GitCommandTimedOut):
        NotesBranchCheck().result(clone=clone_of(notes_repository))

    assert asked == [RemoteSubcommand.FETCH]


def test_a_notes_file_the_branch_lacks_needs_setup(
    notes_repository: ScratchRepository,
):
    """
    The file is the one the clone's setting names.
    """
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.PATH.git_config_key,
        "other.md",
    )

    result = NotesFileCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.NEEDS_SETUP
    assert "has no 'other.md'" in result.detail


def test_a_notes_file_git_cannot_read_is_not_said_to_be_missing(
    notes_repository: ScratchRepository,
):
    """
    The branch lists the file, and the clone lost its text.
    """
    NotesBranchCheck().result(clone=clone_of(notes_repository))
    lose_file(
        git=notes_repository.git,
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES),
        path=ProjectLocation.PERSONAL_NOTES_DOCUMENT.value,
    )

    with pytest.raises(GitCommandFailed):
        NotesFileCheck().result(clone=clone_of(notes_repository))


# %% the upstream


def test_an_upstream_the_project_names_is_found_without_the_notes(
    notes_repository: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    The project's own file is asked first.
    """
    notes_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=UPSTREAM_CONFIGURATION,
    )

    result = StackUpstreamCheck().result(clone=clone_of(notes_repository))

    assert result == CheckResult(
        status=CheckStatus.OK,
        detail="named in the project's committed "
        f"{ProjectLocation.PROJECT_STACK_CONFIGURATION.as_posix()}",
    )
    assert git_calls == []


def test_an_upstream_the_notes_name_is_found(notes_repository: ScratchRepository):
    """
    A project that is no fork names none itself.
    """
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=UPSTREAM_CONFIGURATION,
    )

    result = StackUpstreamCheck().result(clone=clone_of(notes_repository))

    assert result == CheckResult(
        status=CheckStatus.OK,
        detail=f"named in {ProjectLocation.PERSONAL_STACK_CONFIGURATION.as_posix()} "
        f"on '{ScratchBranch.PERSONAL_NOTES}'",
    )


def test_no_upstream_is_context(notes_repository: ScratchRepository):
    """
    Only one skill needs it.
    """
    result = StackUpstreamCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL


BROKEN_STACK_CONFIGURATIONS = [
    pytest.param(
        f"{UPSTREAM_CONFIGURATION}[broken\n".encode(),
        tomllib.TOMLDecodeError,
        id="no TOML",
    ),
    pytest.param(
        f'{StackSetting.UPSTREAM_REPOSITORY} = "project"\n'.encode(),
        MalformedRepositoryError,
        id="no repository",
    ),
    pytest.param(
        f"# caf\u00e9\n{UPSTREAM_CONFIGURATION}".encode("latin-1"),
        UnicodeDecodeError,
        id="no UTF-8",
    ),
    pytest.param(
        UPSTREAM_CONFIGURATION.encode("utf-8-sig"),
        tomllib.TOMLDecodeError,
        id="byte order mark",
    ),
]
"""
What a ``stack.toml`` can hold that nothing reading it can use, and the error it gives.
"""


@pytest.mark.parametrize(("content", "error"), BROKEN_STACK_CONFIGURATIONS)
def test_a_project_configuration_nothing_can_use_gives_no_answer(
    content: bytes, error: type[ValueError], notes_repository: ScratchRepository
):
    """
    The line naming the upstream is there, but may not be taken for an answer.
    """
    path = ProjectLocation.PROJECT_STACK_CONFIGURATION
    notes_repository.write(relative_path=path, content="")
    (notes_repository.project_root / path).write_bytes(content)

    with pytest.raises(error):
        StackUpstreamCheck().result(clone=clone_of(notes_repository))


def test_a_notes_configuration_nothing_can_use_gives_no_answer(
    notes_repository: ScratchRepository,
):
    """
    As one in the project.
    """
    path = ProjectLocation.PERSONAL_STACK_CONFIGURATION
    notes_repository.update_notes_branch_file(
        relative_path=path, content=f"{UPSTREAM_CONFIGURATION}[broken\n"
    )

    with pytest.raises(tomllib.TOMLDecodeError):
        StackUpstreamCheck().result(clone=clone_of(notes_repository))


# %% the Action reading the upstream


@pytest.fixture
def fork_naming_the_upstream(
    notes_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A repository naming its upstream, whose notes remote is also its fork, with
        a plugin of release 1.0.0.
    """
    notes_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=UPSTREAM_CONFIGURATION,
    )
    notes_repository.write_setup_prerequisites()
    notes_repository.release_plugin_as(version="1.0.0")
    return notes_repository


def test_an_action_nobody_asked_for_is_not_looked_for(
    notes_repository: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Only a project with an upstream has a use for it.
    """
    result = UpstreamReviewsActionCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith("not checked - no upstream named")
    assert RemoteSubcommand.LIST_REMOTE not in {call[0] for call in git_calls}


@pytest.mark.parametrize(
    ("installed_release", "status", "says"),
    [
        (None, CheckStatus.INFORMATIONAL, "not installed on "),
        ("v0.9.0", CheckStatus.NEEDS_SETUP, "runs the Action at v0.9.0, not v1.0.0 "),
        ("v1.0.0", CheckStatus.OK, "runs basstler v1.0.0's Action on "),
    ],
)
def test_the_action_is_compared_with_the_session_s_release(
    installed_release: str | None,
    status: CheckStatus,
    says: str,
    fork_naming_the_upstream: ScratchRepository,
):
    """
    The skill reads the upstream without one, but never through another release's.
    """
    clone = clone_of(fork_naming_the_upstream)
    if installed_release is not None:
        ActionInstallation(branch_or_tag=installed_release).install(
            branch=UpstreamReviewsActionUpdate.fork_branch(
                project_root=clone.project_root
            )
        )

    result = UpstreamReviewsActionCheck().result(clone=clone)

    assert result.status is status
    assert says in result.detail


def test_an_action_at_a_newer_release_needs_no_setup(
    fork_naming_the_upstream: ScratchRepository,
):
    """
    Installing the session's release would move every other session's Action back.
    """
    clone = clone_of(fork_naming_the_upstream)
    ActionInstallation(branch_or_tag="v1.1.0").install(
        branch=UpstreamReviewsActionUpdate.fork_branch(project_root=clone.project_root)
    )

    result = UpstreamReviewsActionCheck().result(clone=clone)

    assert result.status is CheckStatus.OK
    assert "runs basstler v1.1.0's Action on " in result.detail


def test_a_plugin_naming_no_release_compares_no_action(
    fork_naming_the_upstream: ScratchRepository,
):
    """
    There is no release the Action should run.
    """
    fork_naming_the_upstream.write_setup_prerequisites()

    result = UpstreamReviewsActionCheck().result(
        clone=clone_of(fork_naming_the_upstream)
    )

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith("not checked - the plugin names no release")


def test_a_fork_that_cannot_be_read_has_no_action_said_to_be_missing(
    fork_naming_the_upstream: ScratchRepository,
):
    """
    The row then is context, as the skill can do without the Action.
    """
    lose_the_remote(fork_naming_the_upstream)

    with pytest.raises(GitCommandFailed):
        UpstreamReviewsActionCheck().result(clone=clone_of(fork_naming_the_upstream))

    assert (
        UpstreamReviewsActionCheck.status_when_unreadable is CheckStatus.INFORMATIONAL
    )
