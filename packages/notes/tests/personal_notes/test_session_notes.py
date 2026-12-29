"""
Tests for :mod:`basstler.personal_notes.session_notes`: finding and fetching the notes a
session starts with.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import ProjectLocation
from basstler.personal_notes.pointer import NotesRepositoryPointer, PointerState
from basstler.personal_notes.session_notes import (
    NotesSource,
    SessionNotes,
    SessionNotesRow,
)
from basstler.shell_configuration import (
    FetchedBranchReference,
    NotesSourceReference,
    PersonalNotesSetting,
)
from basstler.text_file import TextFile

from basstler_testing.constants.notes import RepositoryAddressSample
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server

ORIGIN = PersonalNotesSetting.REMOTE.default
"""
The remote a clone no setting configures reads its notes from.
"""

SEPARATE_NOTES = "- a rule"
"""
The notes of the repository a pointer names.
"""

# %% fetching a session's notes


def fetch_notes(repository: ScratchRepository) -> SessionNotes:
    """
    :param repository: The clone.
    :return: The notes a session in it starts with.
    """
    return SessionNotes.fetch(
        git=GitCommandRunner(
            working_directory=repository.project_root,
            silence_limit=timedelta(seconds=1),
        ),
        environment={},
        retry_command="run-it-again",
    )


def fetched_notes(repository: ScratchRepository) -> str | None:
    """
    :param repository: The clone.
    :return: The personal notes last fetched into it.
    """
    return PersonalNotesBranch.from_clone(
        git=GitCommandRunner(working_directory=repository.project_root), environment={}
    ).text_of(path=ProjectLocation.PERSONAL_NOTES_DOCUMENT)


def fetched_remotes(git_calls: list[tuple[str, ...]]) -> list[str]:
    """
    :param git_calls: Every git command started.
    :return: The remote each fetch among them asked, in order.
    """
    return [call[-2] for call in git_calls if call[0] == RemoteSubcommand.FETCH]


# %% asking each remote once


def test_notes_on_origin_are_fetched_once(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    The fetch that looks for a pointer brings the notes too.
    """
    notes = fetch_notes(unconfigured_clone)

    assert notes == SessionNotes(
        pointer=NotesRepositoryPointer(state=PointerState.NONE),
        source=NotesSource(notes_remote=ORIGIN, serving_remote=ORIGIN),
        missing_access=None,
    )
    assert fetched_remotes(git_calls) == [ORIGIN]
    assert fetched_notes(unconfigured_clone) == "origin's own notes"


def test_notes_on_origin_are_kept_as_served_by_it(
    unconfigured_clone: ScratchRepository,
):
    """
    Later readers find the commit in the reference of the remote that served it.
    """
    fetch_notes(unconfigured_clone)

    git = GitCommandRunner(working_directory=unconfigured_clone.project_root)
    assert git.run(
        GitSubcommand.REVISION_PARSE, NotesSourceReference.CONFIGURED_REMOTE
    ) == git.run(GitSubcommand.REVISION_PARSE, FetchedBranchReference.PERSONAL_NOTES)


def test_an_origin_whose_first_fetch_failed_is_asked_again(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Such as where another session start holds the lock of the pointer's reference.
    """
    unconfigured_clone.lock_reference(
        reference=FetchedBranchReference.NOTES_REPOSITORY_POINTER
    )

    notes = fetch_notes(unconfigured_clone)

    assert notes == SessionNotes(
        pointer=NotesRepositoryPointer(state=PointerState.NOT_READ),
        source=NotesSource(notes_remote=ORIGIN, serving_remote=ORIGIN),
        missing_access=None,
    )
    assert fetched_remotes(git_calls) == [ORIGIN, ORIGIN]
    assert fetched_notes(unconfigured_clone) == "origin's own notes"


def test_a_silent_origin_is_not_asked_again(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Only the remote the current branch follows is still tried.
    """
    unconfigured_clone.track_notes_on_fork()
    with silent_server() as port:
        unconfigured_clone.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.SET_URL,
            ORIGIN,
            f"git://127.0.0.1:{port}/notes",
        )

        notes = fetch_notes(unconfigured_clone)

    assert notes == SessionNotes(
        pointer=NotesRepositoryPointer(state=PointerState.ORIGIN_SILENT),
        source=NotesSource(
            notes_remote=ORIGIN, serving_remote="fork", silent_remotes=(ORIGIN,)
        ),
        missing_access=None,
    )
    assert fetched_remotes(git_calls) == [ORIGIN, "fork"]


def test_no_silent_remote_is_asked_again(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Neither origin nor the notes repository followed before, though the current branch
    follows a remote of the same address.
    """
    unconfigured_clone.track_notes_on_fork()
    with silent_server() as port:
        origin_address = f"git://127.0.0.1:{port}/notes"
        notes_address = f"git://127.0.0.1:{port}/other"
        unconfigured_clone.run_git(
            GitSubcommand.REMOTE, RemoteAction.SET_URL, ORIGIN, origin_address
        )
        unconfigured_clone.run_git(
            GitSubcommand.REMOTE, RemoteAction.SET_URL, "fork", notes_address
        )
        record = PersonalNotesSetting.REMOTE.pointer_record_file(
            project_root=unconfigured_clone.project_root
        )
        record.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=record).write(text=f"{notes_address}\n")

        notes = fetch_notes(unconfigured_clone)

    assert notes.source == NotesSource(
        notes_remote=notes_address,
        serving_remote=None,
        silent_remotes=(ORIGIN, notes_address),
    )
    assert fetched_remotes(git_calls) == [ORIGIN, notes_address]


def test_a_configured_notes_remote_is_the_only_one_asked(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    A setting naming the notes remote leaves origin's pointer unread.
    """
    unconfigured_clone.resolve_notes_remote_to()

    notes = fetch_notes(unconfigured_clone)

    notes_remote = str(unconfigured_clone.notes_remote_path)
    assert notes == SessionNotes(
        pointer=NotesRepositoryPointer(state=PointerState.OVERRIDDEN),
        source=NotesSource(notes_remote=notes_remote, serving_remote=notes_remote),
        missing_access=None,
    )
    assert fetched_remotes(git_calls) == [notes_remote]


def test_a_repository_followed_before_serves_while_origin_cannot_be_read(
    unconfigured_clone: ScratchRepository, tmp_path: Path
):
    """
    An unread pointer leaves the record of the last one standing.
    """
    notes_remote = RepositoryAddressSample.URL
    unconfigured_clone.serve_url_from_notes_remote(clone_url=notes_remote)
    unconfigured_clone.point_origin_at(notes_repository=notes_remote)
    fetch_notes(unconfigured_clone)
    unconfigured_clone.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        ORIGIN,
        (tmp_path / "gone").as_posix(),
    )

    notes = fetch_notes(unconfigured_clone)

    assert notes.pointer.state is PointerState.NOT_READ
    assert notes.source.serving_remote == notes_remote


# %% the repository a pointer names


def test_the_repository_a_pointer_names_serves_the_notes(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Origin is asked for the pointer, and the repository it names for the notes.
    """
    notes_remote = RepositoryAddressSample.URL
    unconfigured_clone.serve_url_from_notes_remote(clone_url=notes_remote)
    unconfigured_clone.point_origin_at(notes_repository=notes_remote)

    notes = fetch_notes(unconfigured_clone)

    assert notes == SessionNotes(
        pointer=NotesRepositoryPointer(
            state=PointerState.NAMES_ANOTHER_REPOSITORY, repository_address=notes_remote
        ),
        source=NotesSource(notes_remote=notes_remote, serving_remote=notes_remote),
        missing_access=None,
    )
    assert fetched_remotes(git_calls) == [ORIGIN, notes_remote]
    assert fetched_notes(unconfigured_clone) == SEPARATE_NOTES


# %% the rows the hook reads


def test_every_row_is_labelled_and_shows_no_credential():
    """
    The pointer's state comes first, and each line of the access is a row of its own.
    """
    address = "notes.example/owner/notes"
    notes = SessionNotes(
        pointer=NotesRepositoryPointer(
            state=PointerState.NAMES_ANOTHER_REPOSITORY,
            repository_address=f"https://user:a-token@{address}",
        ),
        source=NotesSource(
            notes_remote=f"https://user:a-token@{address}",
            serving_remote=f"https://user:a-token@{address}",
        ),
        missing_access="not attached\nattach it",
    )

    assert list(notes.rows()) == [
        (SessionNotesRow.POINTER_STATE, PointerState.NAMES_ANOTHER_REPOSITORY),
        (SessionNotesRow.POINTED_REPOSITORY, f"https://***@{address}"),
        (
            SessionNotesRow.POINTER_CREDENTIAL,
            ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix(),
        ),
        (SessionNotesRow.NOTES_REMOTE, f"https://***@{address}"),
        (SessionNotesRow.MISSING_ACCESS, "not attached"),
        (SessionNotesRow.MISSING_ACCESS, "attach it"),
    ]


def test_notes_no_remote_has_leave_the_remote_out():
    """
    The hook tells by the missing row that there is nothing to write, and by the silent
    remote's why.
    """
    address = "notes.example/owner/notes"
    notes = SessionNotes(
        pointer=NotesRepositoryPointer(state=PointerState.OVERRIDDEN),
        source=NotesSource(
            notes_remote=f"https://user:a-token@{address}",
            serving_remote=None,
            silent_remotes=(f"https://user:a-token@{address}", "fork"),
        ),
        missing_access=None,
    )

    assert list(notes.rows()) == [
        (SessionNotesRow.POINTER_STATE, PointerState.OVERRIDDEN),
        (SessionNotesRow.SILENT_NOTES_REMOTE, f"https://***@{address}"),
        (SessionNotesRow.OTHER_SILENT_REMOTE, "fork"),
    ]


def test_notes_of_the_upstream_are_told_from_those_of_the_notes_remote():
    """
    Nothing is saved to the upstream, so the hook has to know.
    """
    source = NotesSource(notes_remote=ORIGIN, serving_remote="fork")

    assert list(source.rows()) == [(SessionNotesRow.UPSTREAM_REMOTE, "fork")]
