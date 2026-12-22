"""
Tests for :mod:`basstler.setup.notes_checks`: what the notes branch holds.
"""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from basstler.git.commands import (
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
    GitCommandTimedOut,
    RemoteSubcommand,
)
from basstler.github.stack_configuration import StackSetting
from basstler.locations import ProjectLocation
from basstler.plugin_root import PluginRoot
from basstler.setup.notes_checks import (
    NotesBranchCheck,
    NotesFileCheck,
    StackUpstreamCheck,
)
from basstler.setup.report import CheckResult, CheckStatus, InspectedClone
from basstler.shared_read import SharedRead
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.stack import RemoteName
from basstler_testing.lost_git_object import lose_file
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

UPSTREAM_CONFIGURATION = f'{StackSetting.UPSTREAM_REPOSITORY} = "someone/project"\n'
"""
A ``stack.toml`` naming the upstream.
"""


@pytest.fixture
def notes_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository whose configured notes remote has the notes branch,
        in an environment naming none of the notes' settings and a process that read
        nothing yet.
    """
    for setting in PersonalNotesSetting:
        monkeypatch.delenv(setting.environment_variable, raising=False)
    monkeypatch.setattr(SharedRead, "answers", {})
    scratch_repository.write(relative_path="README.md", content="scratch\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


@pytest.fixture
def git_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """
    :return: Every git command a runner starts, in order.
    """
    calls: list[tuple[str, ...]] = []
    attempt = GitCommandRunner.attempt

    def record(runner: GitCommandRunner, *arguments: str, **options) -> object:
        """
        Note the command and run it.
        """
        calls.append(arguments)
        return attempt(runner, *arguments, **options)

    monkeypatch.setattr(GitCommandRunner, "attempt", record)
    return calls


def clone_of(
    repository: ScratchRepository, *, has_fetched_notes: bool = False
) -> InspectedClone:
    """
    :param repository: The repository to check.
    :param has_fetched_notes: Whether it fetched its notes just before.
    :return: The repository as the checks take it.
    """
    return InspectedClone(
        project_root=repository.project_root,
        plugin_root=PluginRoot(directory=repository.plugin_root),
        has_fetched_notes=has_fetched_notes,
    )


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
        "push", "--quiet", "--set-upstream", RemoteName.MINE, ScratchBranch.WORK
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


def test_notes_nothing_fetched_are_fetched_whatever_is_claimed(
    notes_repository: ScratchRepository,
):
    """
    A session start run by hand in a fresh clone holds no notes yet.
    """
    assert not notes_repository.git.commit_or_none(
        reference=FetchedBranchReference.PERSONAL_NOTES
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
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
    )

    result = NotesBranchCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.NEEDS_SETUP
    assert f"on any of: {PersonalNotesSetting.REMOTE.default} - " in result.detail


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
        "config", PersonalNotesSetting.PATH.git_config_key, "other.md"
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
        commit=FetchedBranchReference.PERSONAL_NOTES,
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


def test_a_stack_configuration_that_does_not_parse_names_nothing_for_certain(
    notes_repository: ScratchRepository,
):
    """
    The line naming the upstream is there, and nothing that reads the file can use it.
    """
    notes_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=f"{UPSTREAM_CONFIGURATION}[broken\n",
    )

    with pytest.raises(tomllib.TOMLDecodeError):
        StackUpstreamCheck().result(clone=clone_of(notes_repository))
