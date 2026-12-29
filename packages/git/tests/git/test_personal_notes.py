"""
Tests for git/personal_notes.py: finding, fetching and reading the personal-notes
branch.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.exceptions import NotesBranchMissingError
from basstler.git.personal_notes import (
    NotesBranchFetch,
    PersonalNotesBranch,
    PersonalNotesLocation,
)
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import ProjectLocation
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
)

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

NOTES_FILE = ProjectLocation.PERSONAL_NOTES_DOCUMENT.value
"""
The notes file the published notes branch carries.
"""


def notes_branch(repository: ScratchRepository) -> PersonalNotesBranch:
    """
    :return: The notes branch as *repository*'s own configuration resolves it.
    """
    return PersonalNotesBranch.from_clone(
        git=GitCommandRunner(working_directory=repository.project_root), environment={}
    )


# %% where the notes live


def test_the_location_reads_the_configured_remote(notes_repository):
    """
    The location reads the configured remote.
    """
    location = PersonalNotesLocation.resolve(
        project_root=notes_repository.project_root, environment={}
    )
    assert location == PersonalNotesLocation(
        remote=str(notes_repository.notes_remote_path),
        branch=PersonalNotesSetting.BRANCH.default,
        notes_path=PersonalNotesSetting.PATH.default,
    )


# %% reading what was fetched


def test_a_file_is_read_as_the_last_fetch_brought_it(notes_repository):
    """
    A change published after the fetch is not seen until the next one.
    """
    branch = notes_branch(notes_repository)
    branch.fetch()
    notes_repository.update_notes_branch_file(
        relative_path=NOTES_FILE, content="- a later rule\n"
    )

    assert branch.text_of(path=NOTES_FILE) == "- a rule"


def test_a_file_the_notes_do_not_hold_has_no_text(notes_repository):
    """
    A file missing from the branch is told apart from an empty one.
    """
    branch = notes_branch(notes_repository)
    branch.fetch()

    assert branch.text_of(path=NOTES_FILE.with_name("missing.md")) is None


# %% fetching


def test_fetching_reports_the_configured_remote(notes_repository):
    """
    Fetching reports the configured remote.
    """
    assert notes_branch(notes_repository).fetch() == str(
        notes_repository.notes_remote_path
    )


def test_notes_are_fetched_while_another_session_fetches_them(notes_repository):
    """
    A fetch another session of the clone overtakes still brings the latest notes.
    """
    notes_branch(notes_repository).fetch()
    notes_repository.fetch_notes_elsewhere_during_the_next_fetch(new_notes=NOTES_FILE)
    branch = notes_branch(notes_repository)

    branch.fetch()

    assert (
        branch.git.read_file_at(
            revision=UnresolvedRevision(
                expression=FetchedBranchReference.PERSONAL_NOTES
            ),
            path=NOTES_FILE.as_posix(),
        )
        == "second"
    )


def test_fetching_falls_back_to_the_current_branchs_upstream(notes_repository):
    """
    Fetching falls back to the current branchs upstream.
    """
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    notes_repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        "fork",
        str(notes_repository.notes_remote_path),
    )
    notes_repository.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, "fork", ScratchBranch.WORK
    )
    notes_repository.run_git(
        GitSubcommand.BRANCH,
        GitOption.QUIET,
        GitOption.TRACKED_BRANCH,
        f"fork/{ScratchBranch.WORK}",
    )

    assert notes_branch(notes_repository).fetch() == "fork"


def test_an_unreadable_configured_remote_is_told_though_the_upstream_serves(
    notes_repository,
):
    """
    Whoever needs what only the configured remote holds learns that it was not read.
    """
    notes_repository.track_notes_on_fork()
    unreachable = notes_repository.project_root.parent / "gone.git"
    notes_repository.resolve_notes_remote_to(remote=unreachable)

    fetch = notes_branch(notes_repository).fetch_from_candidates()

    assert fetch.remote == "fork"
    assert str(unreachable) in fetch.failure.arguments


def test_a_configured_remote_without_the_branch_is_no_failure(notes_repository):
    """
    It answered, so nothing is left unknown.
    """
    notes_repository.track_notes_on_fork()
    notes_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(
            notes_repository.project_root.parent / "empty.git"
        )
    )

    fetch = notes_branch(notes_repository).fetch_from_candidates()

    assert fetch == NotesBranchFetch(remote="fork")


def test_the_upstream_stands_in_for_an_unreadable_configured_remote(notes_repository):
    """
    :meth:`PersonalNotesBranch.fetch_unless_absent` raises only where no remote served
    the branch.
    """
    notes_repository.track_notes_on_fork()
    notes_repository.resolve_notes_remote_to(
        remote=notes_repository.project_root.parent / "gone.git"
    )

    assert notes_branch(notes_repository).fetch_unless_absent() == "fork"


@pytest.mark.parametrize("configured_has_the_branch", [True, False])
def test_the_serving_remote_is_the_one_the_branch_was_fetched_from(
    notes_repository, configured_has_the_branch: bool
):
    """
    The upstream has the branch in both cases, and is taken only where the configured
    remote does not.
    """
    if not configured_has_the_branch:
        notes_repository.resolve_notes_remote_to(
            remote=initialize_bare_repository(
                notes_repository.project_root.parent / "empty.git"
            )
        )
    notes_repository.track_notes_on_fork()
    branch = notes_branch(notes_repository)

    assert branch.fetch() == branch.serving_remote()
    assert (branch.serving_remote() == "fork") is not configured_has_the_branch


def test_a_remote_refusing_the_connection_after_the_fetch_still_served_the_branch(
    notes_repository,
):
    """
    The upstream has notes too, which need not be the ones fetched.
    """
    notes_repository.track_notes_on_fork()
    branch = notes_branch(notes_repository)
    served = branch.fetch()
    notes_repository.notes_remote_path.rename(
        notes_repository.project_root.parent / "unreachable.git"
    )
    notes_repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        "fork",
        str(notes_repository.project_root.parent / "unreachable.git"),
    )

    assert branch.serving_remote() == served


def test_the_upstream_serves_the_branch_where_the_configured_remote_does_not_exist(
    notes_repository,
):
    """
    Until the configured remote serves it again.
    """
    configured = notes_repository.notes_remote_path
    notes_repository.track_notes_on_fork()
    notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))
    branch = notes_branch(notes_repository)
    branch.fetch()

    assert branch.serving_remote() == "fork"

    notes_repository.resolve_notes_remote_to(remote=configured)
    recovered = notes_branch(notes_repository)
    recovered.fetch()

    assert recovered.serving_remote() == str(configured)


@pytest.mark.skipif(
    sys.platform != "linux", reason="only Linux allows any bytes in a file's name"
)
def test_a_remote_whose_path_is_not_utf_8_serves_the_branch(
    notes_repository: ScratchRepository,
):
    """
    Git takes any bytes in an address.
    """
    remote = notes_repository.notes_remote_path
    renamed = remote.rename(remote.with_name(os.fsdecode(b"caf\xe9.git")))
    notes_repository.add_remote(name="notes", url=str(renamed))
    notes_repository.resolve_notes_remote_to(remote=Path("notes"))
    branch = notes_branch(notes_repository)

    assert branch.fetch() == "notes"
    assert branch.text_of(path=NOTES_FILE) == "- a rule"


def advance_notes(repository: ScratchRepository) -> GitCommit:
    """
    Publish one more commit to the notes branch, without fetching it.

    :param repository: The repository whose notes remote gets it.
    :return: The commit.
    """
    return RemoteBranch(
        repository=Remote(
            git=GitCommandRunner(working_directory=repository.project_root),
            location=str(repository.notes_remote_path),
        ),
        name=ScratchBranch.PERSONAL_NOTES,
    ).write(files={"another-note.md": "more notes"}, message="Add a note")


@pytest.mark.parametrize("last_served_by_upstream", [True, False])
def test_the_last_of_two_fetches_decides_the_serving_remote(
    notes_repository, last_served_by_upstream: bool
):
    """
    What an earlier session start fetched from the other remote no longer counts.
    """
    notes_repository.track_notes_on_fork()
    configured, unreachable = notes_repository.notes_remote_path, Path("no-such-remote")
    first, last = (
        (configured, unreachable)
        if last_served_by_upstream
        else (unreachable, configured)
    )
    notes_repository.resolve_notes_remote_to(remote=first)
    notes_branch(notes_repository).fetch()
    advance_notes(notes_repository)
    notes_repository.resolve_notes_remote_to(remote=last)
    branch = notes_branch(notes_repository)
    served = branch.fetch()

    assert served == ("fork" if last_served_by_upstream else str(configured))
    assert branch.serving_remote() == served


def test_the_serving_remote_stays_known_on_a_branch_with_another_upstream(
    notes_repository,
):
    """
    The notes stay the ones the fetch read, whatever is checked out since.
    """
    notes_repository.track_notes_on_fork()
    notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))
    branch = notes_branch(notes_repository)
    served = branch.fetch()
    notes_repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "a-branch-without-upstream",
    )

    assert branch.candidate_remotes() == ["no-such-remote"]
    assert branch.serving_remote() == served


def test_notes_fetched_before_their_remote_was_kept_are_the_configured_remotes(
    notes_repository,
):
    """
    An earlier release kept the notes alone.
    """
    notes_repository.track_notes_on_fork()
    git = GitCommandRunner(working_directory=notes_repository.project_root)
    git.run(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES,
        SymbolicReference.HEAD,
    )

    assert notes_branch(notes_repository).serving_remote() == str(
        notes_repository.notes_remote_path
    )


@pytest.mark.parametrize("cut_off_remote_is_configured", [True, False])
def test_a_fetch_cut_off_before_its_remote_is_kept_leaves_the_configured_one_named(
    notes_repository, cut_off_remote_is_configured: bool
):
    """
    The earlier fetch's remote did not serve the notes that are there now.
    """
    notes_repository.track_notes_on_fork()
    configured = str(notes_repository.notes_remote_path)
    if cut_off_remote_is_configured:
        notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))
    earlier = notes_branch(notes_repository).fetch()
    notes_repository.resolve_notes_remote_to()
    branch = notes_branch(notes_repository)
    advance_notes(notes_repository)
    cut_off = configured if cut_off_remote_is_configured else "fork"
    branch.git.run(
        RemoteSubcommand.FETCH,
        cut_off,
        f"+{ScratchBranch.PERSONAL_NOTES}:{FetchedBranchReference.PERSONAL_NOTES}",
    )

    assert earlier != cut_off
    assert branch.serving_remote() == configured


def test_a_remote_that_cannot_be_kept_still_serves_the_notes(notes_repository):
    """
    The upstream has the branch too, and is no fallback for a fetch that worked.
    """
    notes_repository.track_notes_on_fork()
    configured = str(notes_repository.notes_remote_path)
    branch = notes_branch(notes_repository)
    notes_repository.lock_reference(
        reference=branch.source_reference(remote=configured)
    )

    assert branch.fetch() == configured
    assert branch.serving_remote() == configured


def test_fetching_a_missing_branch_names_every_remote_tried(notes_repository):
    """
    Fetching a missing branch names every remote tried.
    """
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    with pytest.raises(NotesBranchMissingError) as raised:
        notes_branch(notes_repository).fetch()
    assert raised.value.attempted_remotes == (str(empty_remote),)
