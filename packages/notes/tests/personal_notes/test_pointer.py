"""
Tests for :mod:`basstler.personal_notes.pointer`: the repository origin's notes branch
says the notes live in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.locations import ProjectLocation
from basstler.personal_notes.pointer import (
    NotesRepositoryPointer,
    NotesRepositoryPointerFollower,
    PointerState,
)
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.constants.notes import AddressOfNoRepository
from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import ScratchRepository

NOTES_REPOSITORY = "https://notes.example/owner/project-notes"
"""
A repository of the notes' own.
"""

# %% following a clone's pointer


def follow_pointer(
    repository: ScratchRepository, **environment: str
) -> NotesRepositoryPointer:
    """
    :param repository: The clone.
    :param environment: The variables of the session.
    :return: The clone's pointer, followed.
    """
    return NotesRepositoryPointerFollower(
        git=GitCommandRunner(working_directory=repository.project_root),
        environment=environment,
    ).follow()


def notes_remote(repository: ScratchRepository) -> str:
    """
    :param repository: The clone.
    :return: The remote its notes are read from.
    """
    return PersonalNotesSetting.REMOTE.resolve(
        project_root=repository.project_root, environment={}
    )


# %% the repository a pointer names


def test_the_repository_a_pointer_names_becomes_the_notes_remote(
    unconfigured_clone: ScratchRepository,
):
    """
    Everything reading the notes later finds it recorded.
    """
    unconfigured_clone.point_origin_at(notes_repository=NOTES_REPOSITORY)

    pointer = follow_pointer(unconfigured_clone)

    assert pointer == NotesRepositoryPointer(
        state=PointerState.NAMES_ANOTHER_REPOSITORY, repository_address=NOTES_REPOSITORY
    )
    assert notes_remote(unconfigured_clone) == NOTES_REPOSITORY


@dataclass(frozen=True, kw_only=True)
class OriginAddress:
    """
    A URL a pointer names, beside the one origin has.
    """

    pointed: str
    """
    The URL in the pointer.
    """

    state: PointerState
    """
    What becomes of the pointer.
    """

    origin: str = "https://notes.example/owner/project"
    """
    The URL of origin.
    """


@pytest.mark.parametrize(
    "address",
    [
        OriginAddress(
            pointed="https://notes.example/owner/project",
            state=PointerState.NAMES_ITS_OWN_REPOSITORY,
        ),
        OriginAddress(
            pointed="git@notes.example:Owner/Project.git",
            state=PointerState.NAMES_ITS_OWN_REPOSITORY,
        ),
        OriginAddress(
            pointed="https://notes.example/owner/project.git/",
            state=PointerState.NAMES_ITS_OWN_REPOSITORY,
        ),
        OriginAddress(
            pointed="https://another.example/owner/project",
            state=PointerState.NAMES_NO_OTHER_REPOSITORY,
        ),
        OriginAddress(
            pointed="https://another.example/owner/project.git/",
            state=PointerState.NAMES_NO_OTHER_REPOSITORY,
        ),
        OriginAddress(
            pointed="https://notes.example/owner/project-notes",
            state=PointerState.NAMES_ANOTHER_REPOSITORY,
        ),
    ],
    ids=lambda address: address.pointed,
)
def test_a_pointer_is_compared_with_origin_by_the_repository_it_names(
    unconfigured_clone: ScratchRepository, address: OriginAddress
):
    """
    However either URL spells it; one of origin's name on another host is refused.
    """
    unconfigured_clone.point_origin_at(notes_repository=address.pointed)
    unconfigured_clone.serve_origin_as(clone_url=address.origin)

    assert follow_pointer(unconfigured_clone) == NotesRepositoryPointer(
        state=address.state, repository_address=address.pointed
    )


def test_a_pointer_may_name_a_remote_of_the_clone(
    unconfigured_clone: ScratchRepository,
):
    """
    Whatever address the clone gives that remote.
    """
    unconfigured_clone.add_remote(
        name="notes", url=unconfigured_clone.notes_remote_path.as_posix()
    )
    unconfigured_clone.point_origin_at(notes_repository="notes")

    assert follow_pointer(unconfigured_clone) == NotesRepositoryPointer(
        state=PointerState.NAMES_ANOTHER_REPOSITORY, repository_address="notes"
    )
    assert notes_remote(unconfigured_clone) == "notes"


def test_a_pointer_to_another_name_of_origin_names_origin(
    unconfigured_clone: ScratchRepository,
):
    """
    The clone has two remotes with one address.
    """
    unconfigured_clone.add_remote(
        name="second-name",
        url=unconfigured_clone.run_git(
            GitSubcommand.REMOTE, RemoteAction.GET_URL, RemoteName.ORIGIN
        ).stdout.strip(),
    )
    unconfigured_clone.point_origin_at(notes_repository="second-name")

    assert follow_pointer(unconfigured_clone) == NotesRepositoryPointer(
        state=PointerState.NAMES_ITS_OWN_REPOSITORY, repository_address="second-name"
    )


@pytest.mark.parametrize("text", AddressOfNoRepository)
def test_a_pointer_to_no_repository_is_not_followed(
    unconfigured_clone: ScratchRepository, text: str
):
    """
    What it holds is not passed on, so it reaches no git command as a remote.
    """
    unconfigured_clone.point_origin_at(notes_repository=text)

    assert follow_pointer(unconfigured_clone) == NotesRepositoryPointer(
        state=PointerState.NAMES_NO_OTHER_REPOSITORY
    )


@pytest.mark.parametrize(
    ("pointer_text", "state"),
    [(None, PointerState.NONE), ("", PointerState.NAMES_NO_OTHER_REPOSITORY)],
    ids=["no pointer", "an empty pointer"],
)
def test_a_pointer_naming_nothing_returns_the_notes_to_origin(
    unconfigured_clone: ScratchRepository,
    pointer_text: str | None,
    state: PointerState,
):
    """
    The repository followed before is forgotten.
    """
    unconfigured_clone.point_origin_at(notes_repository=NOTES_REPOSITORY)
    follow_pointer(unconfigured_clone)
    unconfigured_clone.publish_origin_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "origin's own notes"}
        if pointer_text is None
        else {ProjectLocation.NOTES_REPOSITORY_POINTER: pointer_text}
    )

    pointer = follow_pointer(unconfigured_clone)

    assert pointer == NotesRepositoryPointer(state=state)
    assert notes_remote(unconfigured_clone) == PersonalNotesSetting.REMOTE.default


# %% a pointer that is not read


def test_an_origin_that_cannot_be_read_keeps_the_repository_followed_before(
    unconfigured_clone: ScratchRepository, tmp_path: Path
):
    """
    An answer that did not come says nothing about the pointer.
    """
    unconfigured_clone.point_origin_at(notes_repository=NOTES_REPOSITORY)
    follow_pointer(unconfigured_clone)
    unconfigured_clone.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        (tmp_path / "gone").as_posix(),
    )

    pointer = follow_pointer(unconfigured_clone)

    assert pointer == NotesRepositoryPointer(state=PointerState.NOT_READ)
    assert notes_remote(unconfigured_clone) == NOTES_REPOSITORY


def test_a_remote_named_in_git_config_leaves_the_pointer_unread(
    unconfigured_clone: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    Origin is not even asked.
    """
    unconfigured_clone.point_origin_at(notes_repository=NOTES_REPOSITORY)
    unconfigured_clone.resolve_notes_remote_to()

    pointer = follow_pointer(unconfigured_clone)

    assert pointer == NotesRepositoryPointer(state=PointerState.OVERRIDDEN)
    assert git_calls == []


def test_a_remote_named_in_the_environment_leaves_the_pointer_unread(
    unconfigured_clone: ScratchRepository,
):
    """
    A session's variable names the remote as git config does.
    """
    unconfigured_clone.point_origin_at(notes_repository=NOTES_REPOSITORY)

    pointer = follow_pointer(
        unconfigured_clone,
        **{PersonalNotesSetting.REMOTE.environment_variable: "elsewhere"},
    )

    assert pointer == NotesRepositoryPointer(state=PointerState.OVERRIDDEN)


# %% showing it


def test_a_credential_in_the_pointer_is_not_shown():
    """
    The address is shown as it can be, and the credential is known to be there.
    """
    pointer = NotesRepositoryPointer(
        state=PointerState.NAMES_ANOTHER_REPOSITORY,
        repository_address="https://user:a-token@notes.example/owner/notes",
    )

    assert pointer.shown_repository_address == "https://***@notes.example/owner/notes"
    assert pointer.holds_credential


def test_a_pointer_without_a_credential_is_shown_whole():
    """
    Nothing is hidden, so nothing is reported.
    """
    pointer = NotesRepositoryPointer(
        state=PointerState.NAMES_ANOTHER_REPOSITORY, repository_address=NOTES_REPOSITORY
    )

    assert pointer.shown_repository_address == NOTES_REPOSITORY
    assert not pointer.holds_credential
