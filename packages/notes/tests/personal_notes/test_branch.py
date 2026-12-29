"""
Tests for personal_notes/branch.py: writing the personal-notes branch.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.bash import LocatedProgram
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.reference import (
    ReferenceNamespace,
    RevisionSuffix,
    SymbolicReference,
)
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.personal_notes.exceptions import (
    NotesNotStoredError,
    NotesPushRejectedError,
    NotesPushUnconfirmedError,
    NotesRepositoryNotReachedError,
    PointerNotFollowedError,
    PointerToNoOtherRepositoryError,
    UnsafeNotesPathError,
)
from basstler.directory_tree import DirectoryTree
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.exceptions import NotesBranchMissingError
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.personal_notes.branch import (
    NOTES_TO_SAVE_REFERENCES,
    NotesBranchWriter,
    NotesEdit,
    NotesFileChanges,
    NotesToSave,
    NotesWriteOutcome,
    ScratchWorktree,
)
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.personal_notes.pointer import NOTES_REPOSITORY_POINTER_KEY
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.stack import RemoteName
from basstler_testing.recorded_hook_start import RecordedHookStart
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    ScriptRunningHookVariable,
)
from basstler_testing.constants.notes import (
    KEPT_NOTES_PATH,
    AddressOfNoRepository,
    AddressOfTheProject,
    AddressOnThisComputer,
    RepositoryAddressSample,
    ScratchBranch,
)
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.saves_during_a_push import (
    LostNotesRemote,
    SaveDuringPush,
    run_during_the_next_push,
)
from basstler_testing.scratch_repository import (
    GitHook,
    ScratchRepository,
    initialize_bare_repository,
)

NOTES_FILE = PurePosixPath(".claude/personal/cram-notes.md")
"""
The notes file the published notes branch carries.
"""


@pytest.fixture
def notes_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository on a work branch, whose configured notes remote carries a
    published notes branch.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(files={NOTES_FILE: "- a rule\n"})
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def notes_branch(repository: ScratchRepository) -> PersonalNotesBranch:
    """
    :return: The notes branch as *repository*'s own configuration resolves it.
    """
    return PersonalNotesBranch.from_clone(
        git=GitCommandRunner(working_directory=repository.project_root), environment={}
    )


def notes_commit_count(repository: ScratchRepository) -> int:
    """
    :return: How many commits the notes remote's branch holds.
    """
    return int(
        GitCommandRunner(working_directory=repository.notes_remote_path).run(
            GitSubcommand.REVISION_LIST, GitOption.COUNT, ScratchBranch.PERSONAL_NOTES
        )
    )


# %% writing


def test_notes_are_written_where_the_repository_state_cannot_be(notes_repository):
    """
    Writing the notes needs the clone's references only.
    """
    branch = notes_branch(notes_repository)
    state = branch.git.repository_state_path(location=RepositoryStateLocation.DIRECTORY)
    DirectoryTree(root=state).remove()
    TextFile(path=state).write(text="a file where the directory belongs")
    notes_repository.track_notes_on_fork()
    notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))

    assert (
        NotesBranchWriter(branch=notes_branch(notes_repository)).write(
            edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "a note\n"}),
            message="Add a note",
        )
        is NotesWriteOutcome.PUSHED
    )


# %% saving only to the notes repository that is named


@dataclass(frozen=True, kw_only=True)
class UpstreamHoldingNotes:
    """
    A remote the current branch tracks, which has a notes branch of its own.
    """

    repository: ScratchRepository
    """
    The clone.
    """

    name: str
    """
    The remote's name.
    """

    def set_up(self) -> None:
        """
        Add the remote with its notes branch, and track it from the current branch.
        """
        address = initialize_bare_repository(
            self.repository.project_root.parent / f"{self.name}.git"
        )
        git = self.repository.run_git
        git(GitSubcommand.REMOTE, RemoteAction.ADD, self.name, str(address))
        git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            self.name,
            f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{ScratchBranch.WORK}",
        )
        git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            self.name,
            ScratchBranch.PERSONAL_NOTES,
        )
        git(RemoteSubcommand.FETCH, GitOption.QUIET, self.name)
        git(
            *(GitSubcommand.BRANCH, GitOption.QUIET, GitOption.TRACKED_BRANCH),
            f"{self.name}/{ScratchBranch.WORK}",
        )

    def save_a_note(self) -> None:
        """
        Move the remote's notes branch on by a commit.
        """
        git = GitCommandRunner(working_directory=self.repository.project_root)
        saved = git.run(
            *(
                GitSubcommand.COMMIT_TREE,
                f"{ScratchBranch.PERSONAL_NOTES}{RevisionSuffix.TREE}",
            ),
            *(
                GitOption.PARENT,
                ScratchBranch.PERSONAL_NOTES,
                GitOption.MESSAGE,
                "Save a note",
            ),
        )
        git.run(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            self.name,
            f"{saved}:{ScratchBranch.PERSONAL_NOTES}",
        )

    def notes_commit(self) -> str:
        """
        :return: The commit of the remote's notes branch.
        """
        return self.repository.run_git(
            RemoteSubcommand.LIST_REMOTE,
            self.name,
            f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
        ).stdout


@pytest.fixture(params=["origin", "fork"])
def upstream_holding_notes(
    request: pytest.FixtureRequest, notes_repository: ScratchRepository
) -> UpstreamHoldingNotes:
    """
    The project's own repository, or a fork of it, as the current branch's upstream; git
    config names another repository for the notes.
    """
    upstream = UpstreamHoldingNotes(repository=notes_repository, name=request.param)
    upstream.set_up()
    return upstream


def write_a_note(repository: ScratchRepository) -> NotesWriteOutcome:
    """
    :param repository: The clone to save from.
    :return: What saving one note did.
    """
    return NotesBranchWriter(branch=notes_branch(repository)).write(
        edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "a note\n"}),
        message="Add a note",
    )


def test_nothing_is_saved_elsewhere_where_the_named_repository_is_unreachable(
    notes_repository, upstream_holding_notes: UpstreamHoldingNotes
):
    """
    The error names the repository.
    """
    named = notes_repository.notes_remote_path
    named.rename(named.with_name("unreachable.git"))
    commit_before = upstream_holding_notes.notes_commit()

    with pytest.raises(NotesRepositoryNotReachedError) as raised:
        write_a_note(notes_repository)

    assert raised.value.remote == str(named)
    assert upstream_holding_notes.notes_commit() == commit_before


def test_nothing_is_saved_elsewhere_where_the_named_repository_has_no_notes_branch(
    notes_repository, upstream_holding_notes: UpstreamHoldingNotes
):
    """
    The branch is to be created in the named repository, the only one tried.
    """
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    commit_before = upstream_holding_notes.notes_commit()

    with pytest.raises(NotesBranchMissingError) as raised:
        write_a_note(notes_repository)

    assert raised.value.attempted_remotes == (str(empty_remote),)
    assert upstream_holding_notes.notes_commit() == commit_before


def publish_pointer(
    repository: ScratchRepository,
    *,
    notes_repository: str = RepositoryAddressSample.URL,
) -> None:
    """
    Leave only a pointer on ``origin``'s notes branch, and nothing else naming where the
    notes are kept.

    :param repository: The clone.
    :param notes_repository: What the pointer names.
    """
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                repository.notes_repository_pointer(repository=notes_repository)
            )
        }
    )


@pytest.mark.parametrize("a_setting_names_a_missing_remote", [True, False])
def test_nothing_is_saved_beside_a_pointer_to_another_repository(
    notes_repository, a_setting_names_a_missing_remote: bool
):
    """
    No session start followed the pointer yet.
    """
    publish_pointer(notes_repository)
    if a_setting_names_a_missing_remote:
        notes_repository.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.SET_UPSTREAM,
            RemoteName.ORIGIN,
            ScratchBranch.WORK,
        )
        notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))

    with pytest.raises(PointerNotFollowedError) as raised:
        write_a_note(notes_repository)

    assert raised.value.remote == RepositoryAddressSample.URL


@pytest.mark.parametrize("origin_is_named_in_git_config", [True, False])
def test_notes_are_saved_beside_a_pointer_that_moves_them_nowhere(
    notes_repository, origin_is_named_in_git_config: bool
):
    """
    Git config wins over the pointer, and a pointer naming its own repository is none.
    """
    publish_pointer(notes_repository)
    if origin_is_named_in_git_config:
        notes_repository.resolve_notes_remote_to(remote=Path("origin"))
    else:
        notes_repository.publish_origin_notes_branch(
            files={
                ProjectLocation.NOTES_REPOSITORY_POINTER: (
                    notes_repository.notes_repository_pointer(
                        repository=str(notes_repository.work_remote_path)
                    )
                )
            }
        )

    assert write_a_note(notes_repository) is NotesWriteOutcome.PUSHED


@pytest.fixture
def fork_holding_notes(notes_repository: ScratchRepository) -> UpstreamHoldingNotes:
    """
    A fork the current branch tracks, whose notes branch holds no pointer; nothing names
    where the notes are kept.
    """
    fork = UpstreamHoldingNotes(repository=notes_repository, name="fork")
    fork.set_up()
    notes_repository.publish_origin_notes_branch(files={"a-file.md": "a note\n"})
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    return fork


@pytest.mark.parametrize("origin_is_named", [True, False])
def test_nothing_is_saved_where_origin_does_not_answer(
    fork_holding_notes: UpstreamHoldingNotes, origin_is_named: bool
):
    """
    Only ``origin`` could say whether the notes are kept elsewhere.
    """
    repository = fork_holding_notes.repository
    if origin_is_named:
        repository.resolve_notes_remote_to(remote=Path("origin"))
    origin = repository.work_remote_path
    origin.rename(origin.with_name("unreachable.git"))
    commit_before = fork_holding_notes.notes_commit()

    with pytest.raises(NotesRepositoryNotReachedError) as raised:
        write_a_note(repository)

    assert raised.value.remote == "origin"
    assert fork_holding_notes.notes_commit() == commit_before


def test_notes_are_saved_to_the_upstream_where_origin_has_no_notes_branch(
    fork_holding_notes: UpstreamHoldingNotes,
):
    """
    ``origin`` answers, so nothing names another repository.
    """
    repository = fork_holding_notes.repository
    repository.run_git(
        *(RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN),
        f":{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
    )
    commit_before = fork_holding_notes.notes_commit()

    assert write_a_note(repository) is NotesWriteOutcome.PUSHED
    assert fork_holding_notes.notes_commit() != commit_before


def test_a_missing_remote_in_a_setting_does_not_hide_the_pointer_of_origin(
    fork_holding_notes: UpstreamHoldingNotes,
):
    """
    Nothing is saved to the fork either, whose notes branch holds no pointer.
    """
    repository = fork_holding_notes.repository
    repository.resolve_notes_remote_to()
    publish_pointer(repository)
    repository.resolve_notes_remote_to(remote=Path("no-such-remote"))
    commit_before = fork_holding_notes.notes_commit()

    with pytest.raises(PointerNotFollowedError):
        write_a_note(repository)

    assert fork_holding_notes.notes_commit() == commit_before


@pytest.mark.parametrize("the_key_is_mistyped", [True, False])
def test_a_pointer_that_names_no_other_repository_stops_a_write(
    notes_repository, the_key_is_mistyped: bool
):
    """
    Its key is mistyped, or it names the project's own repository on another host.
    """
    publish_pointer(notes_repository)
    notes_repository.serve_origin_as(clone_url="https://one.example/a/project.git")
    pointer = notes_repository.notes_repository_pointer(
        repository="https://another.example/a/project.git"
    )
    notes_repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                pointer.replace("repository =", "repositry =")
                if the_key_is_mistyped
                else pointer
            )
        }
    )

    with pytest.raises(PointerToNoOtherRepositoryError) as raised:
        write_a_note(notes_repository)

    assert raised.value.remote == "origin"


def test_a_pointer_to_origin_in_another_form_leaves_the_notes_there(notes_repository):
    """
    A pointer that moves the notes nowhere stops no write.
    """
    publish_pointer(notes_repository)
    notes_repository.serve_origin_as(clone_url=AddressOfTheProject.URL)
    notes_repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                notes_repository.notes_repository_pointer(
                    repository=AddressOfTheProject.SSH_ADDRESS
                )
            )
        }
    )

    assert write_a_note(notes_repository) is NotesWriteOutcome.PUSHED


def test_notes_the_clone_cannot_store_are_reported_as_that(notes_repository):
    """
    The repository answered, so it is not what has to be made reachable.
    """
    references = notes_repository.project_root / ".git" / NOTES_TO_SAVE_REFERENCES
    references.parent.mkdir(parents=True, exist_ok=True)
    references.write_bytes(b"")

    with pytest.raises(NotesNotStoredError) as raised:
        write_a_note(notes_repository)

    assert raised.value.git_directory == notes_repository.project_root / ".git"


@pytest.mark.parametrize(
    "address",
    [
        AddressOfNoRepository.OPTION,
        AddressOfNoRepository.HELPER,
        AddressOfNoRepository.MISSING_REMOTE,
    ],
)
def test_a_pointer_must_name_a_repository(notes_repository, address: str):
    """
    The write is refused, and the text reaches no git command.
    """
    publish_pointer(notes_repository, notes_repository=address)

    with pytest.raises(PointerToNoOtherRepositoryError):
        write_a_note(notes_repository)


@pytest.mark.parametrize("form", AddressOnThisComputer)
def test_a_pointer_into_this_computer_stops_a_write(
    notes_repository, form: AddressOnThisComputer
):
    """
    Though a repository with a notes branch is there.
    """
    notes_repository.keep_notes_inside_the_project(relative_path=KEPT_NOTES_PATH)
    address = form.in_project(
        project_root=notes_repository.project_root, relative_path=KEPT_NOTES_PATH
    )
    publish_pointer(notes_repository, notes_repository=address)

    with pytest.raises(PointerToNoOtherRepositoryError):
        write_a_note(notes_repository)


def test_a_pointer_may_name_a_remote_of_the_clone(notes_repository):
    """
    Whatever address the clone gives that remote.
    """
    remote_name = AddressOfNoRepository.MISSING_REMOTE
    notes_repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.ADD, remote_name, KEPT_NOTES_PATH.as_posix()
    )
    publish_pointer(notes_repository, notes_repository=remote_name)

    with pytest.raises(PointerNotFollowedError) as raised:
        write_a_note(notes_repository)

    assert raised.value.remote == remote_name


def test_a_write_reads_one_commit_whatever_another_session_fetches(notes_repository):
    """
    The commit it was handed stays the one it edits.
    """
    branch = notes_branch(notes_repository)
    fetched = NotesToSave(branch=branch).fetch()

    notes_repository.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES,
        ScratchBranch.WORK,
    )

    with ScratchWorktree(git=branch.git, revision=fetched.commit) as worktree:
        assert worktree.commit_at(revision=UnresolvedRevision.head) == fetched.commit


def test_origin_named_in_the_environment_is_saved_to_beside_its_pointer(
    notes_repository,
):
    """
    What names ``origin`` wins over the pointer, as it does for the hooks.
    """
    publish_pointer(notes_repository)
    branch = replace(
        notes_branch(notes_repository),
        location=PersonalNotesLocation.resolve(
            project_root=notes_repository.project_root,
            environment={PersonalNotesSetting.REMOTE.environment_variable: "origin"},
        ),
    )

    assert NotesToSave(branch=branch).fetch().remote == "origin"


def test_the_pointers_key_is_the_one_the_hooks_read(notes_repository):
    """
    The package and the hooks read the same pointer.
    """
    notes_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
    )

    assert NOTES_REPOSITORY_POINTER_KEY == notes_repository.configuration_value(
        variable_name=ConfigurationVariable.NOTES_REPOSITORY_POINTER_KEY
    )


# %% writing


def test_writing_pushes_the_file(notes_repository):
    """
    A written file reaches the notes remote's branch.
    """
    path = PurePosixPath(".claude/personal/pr-progress/work.md")
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={path: "- Next: a step.\n"}),
        message="Save progress",
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=path) == "- Next: a step.\n"


def test_a_write_leaves_the_clone_holding_what_it_pushed(notes_repository):
    """
    Whoever reads the notes next needs no fetch to see the write.
    """
    branch = notes_branch(notes_repository)

    NotesBranchWriter(branch=branch).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert branch.text_of(path=NOTES_FILE) == "- another rule"
    assert branch.serving_remote() == str(notes_repository.notes_remote_path)


def test_a_write_to_notes_fetched_before_fetches_nothing(notes_repository, git_calls):
    """
    The session's own fetch is recent enough to start from.
    """
    branch = notes_branch(notes_repository)
    branch.fetch()
    git_calls.clear()

    outcome = NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=NOTES_FILE) == "- another rule\n"
    assert RemoteSubcommand.FETCH not in [call[0] for call in git_calls]


def test_notes_fetched_before_from_the_upstream_are_not_saved_there(
    notes_repository, upstream_holding_notes: UpstreamHoldingNotes
):
    """
    A session reads them there, but the repository a setting names has no notes branch.
    """
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    branch = notes_branch(notes_repository)
    assert branch.fetch() == upstream_holding_notes.name
    commit_before = upstream_holding_notes.notes_commit()

    with pytest.raises(NotesBranchMissingError) as raised:
        NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
            edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
            message="Save notes",
        )

    assert raised.value.attempted_remotes == (str(empty_remote),)
    assert upstream_holding_notes.notes_commit() == commit_before


def test_a_write_does_not_start_from_what_the_notes_remote_served_earlier(
    notes_repository, upstream_holding_notes: UpstreamHoldingNotes
):
    """
    The last fetch read the upstream, as the notes' own remote was away.
    """
    branch = notes_branch(notes_repository)
    branch.fetch()
    notes_repository.update_notes_branch_file(
        relative_path="another-note.md", content="saved elsewhere\n"
    )
    remote = notes_repository.notes_remote_path
    away = remote.rename(remote.with_name("away.git"))
    upstream_holding_notes.save_a_note()
    assert branch.fetch() == upstream_holding_notes.name
    away.rename(remote)

    outcome = NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert outcome == NotesWriteOutcome.PUSHED
    assert branch.text_of(path="another-note.md") == "saved elsewhere"


def test_notes_fetched_before_are_not_pushed_to_a_repository_named_since(
    notes_repository, git_calls
):
    """
    Which repository served them is known, whatever the setting names now.
    """
    notes_branch(notes_repository).fetch()
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)

    with pytest.raises(NotesBranchMissingError) as raised:
        NotesBranchWriter(
            branch=notes_branch(notes_repository), has_fetched_notes=True
        ).write(
            edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
            message="Save notes",
        )

    assert raised.value.attempted_remotes == (str(empty_remote),)
    assert RemoteSubcommand.PUSH not in [call[0] for call in git_calls]


@pytest.mark.skipif(
    sys.platform != "linux", reason="only Linux allows any bytes in a file's name"
)
def test_notes_are_saved_to_a_remote_whose_path_is_not_utf_8(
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
    branch.fetch()

    outcome = NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert outcome == NotesWriteOutcome.PUSHED
    branch.fetch()
    assert branch.text_of(path=NOTES_FILE) == "- another rule"


def test_nothing_is_saved_beside_a_pointer_fetched_before(notes_repository):
    """
    No session start followed it.
    """
    publish_pointer(notes_repository)
    branch = notes_branch(notes_repository)
    branch.fetch()

    with pytest.raises(PointerNotFollowedError) as raised:
        NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
            edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
            message="Save notes",
        )

    assert raised.value.remote == RepositoryAddressSample.URL


def test_a_push_rejected_for_notes_that_moved_on_starts_from_a_new_fetch(
    notes_repository,
):
    """
    What another session saved since the fetch is kept.
    """
    branch = notes_branch(notes_repository)
    branch.fetch()
    notes_repository.update_notes_branch_file(
        relative_path="another-note.md", content="saved elsewhere\n"
    )

    outcome = NotesBranchWriter(
        branch=branch, push_attempts=2, has_fetched_notes=True
    ).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=NOTES_FILE) == "- another rule\n"
    assert branch.text_of(path="another-note.md") == "saved elsewhere"


def test_writing_ignores_the_projects_commit_hooks(notes_repository):
    """
    A pre-commit hook of the project that rejects every commit does not stop the write.
    """
    notes_repository.reject_every_commit()
    path = PurePosixPath(".claude/personal/pr-progress/work.md")
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={path: "- Next: a step.\n"}),
        message="Save progress",
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=path) == "- Next: a step.\n"


def test_writing_pushes_a_new_file_the_clone_ignores(notes_repository):
    """
    What a person keeps out of the project's commits still belongs on the notes branch.
    """
    notes_repository.ignore_every_file()
    path = PurePosixPath(".claude/personal/pr-progress/work.md")
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={path: "- Next: a step.\n"}),
        message="Save progress",
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=path) == "- Next: a step.\n"


def test_writing_unchanged_content_pushes_nothing(notes_repository):
    """Writing unchanged content pushes nothing."""
    commits_before = notes_commit_count(notes_repository)
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- a rule\n"}), message="Save notes"
    )
    assert outcome == NotesWriteOutcome.UNCHANGED
    assert notes_commit_count(notes_repository) == commits_before


def test_writing_ignores_the_projects_checkout_hook(notes_repository):
    """
    A post-checkout hook of the project that fails does not stop the write.
    """
    notes_repository.fail_after_every_checkout()
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=NOTES_FILE) == "- another rule\n"


def test_writing_none_removes_the_path(notes_repository):
    """
    Writing no content for a path removes it from the notes remote's branch.
    """
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={NOTES_FILE: None}), message="Remove notes"
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert notes_repository.published_file(path=NOTES_FILE) is None


def test_writing_leaves_no_worktree_behind(notes_repository):
    """Writing leaves no worktree behind."""
    worktrees_before = notes_repository.run_git(
        GitSubcommand.WORKTREE, WorktreeAction.LIST
    ).stdout
    NotesBranchWriter(branch=notes_branch(notes_repository)).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )
    assert (
        notes_repository.run_git(GitSubcommand.WORKTREE, WorktreeAction.LIST).stdout
        == worktrees_before
    )


@pytest.mark.parametrize(
    "path", [PurePosixPath("/etc/passwd"), PurePosixPath(".claude/../outside.md")]
)
def test_writing_outside_the_branch_is_refused(notes_repository, path):
    """Writing outside the branch is refused."""
    commits_before = notes_commit_count(notes_repository)
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    with pytest.raises(UnsafeNotesPathError):
        writer.write(edit=NotesFileChanges(changes={path: "x\n"}), message="Escape")
    assert notes_commit_count(notes_repository) == commits_before


# %% a push another writer races


RACING_FILE = PurePosixPath(".claude/personal/pr-progress/other.md")
"""
The file another writer changes while an edit is being applied.
"""


@dataclass(kw_only=True)
class RacedEdit(NotesEdit):
    """
    An edit during whose first applications another writer pushes to the notes branch,
    so the push following each of them is rejected.
    """

    repository: ScratchRepository
    """
    The repository whose notes remote the other writer pushes to.
    """

    raced_applications: int
    """
    How many applications another writer races.
    """

    applications: int = 0
    """
    How many times the edit has been applied.
    """

    def apply(self, *, root: Path) -> None:
        self.applications += 1
        if self.applications <= self.raced_applications:
            self.repository.update_notes_branch_file(
                relative_path=RACING_FILE, content=f"- race {self.applications}\n"
            )
        NotesFileChanges(changes={NOTES_FILE: "- the edit\n"}).apply(root=root)


def test_a_rejected_push_is_applied_again_to_the_branch_it_lost_to(notes_repository):
    """A rejected push is applied again to the branch it lost to."""
    edit = RacedEdit(repository=notes_repository, raced_applications=1)
    writer = NotesBranchWriter(branch=notes_branch(notes_repository), push_attempts=2)

    outcome = writer.write(edit=edit, message="Save notes")

    checkout = notes_repository.clone_notes_branch(
        destination=notes_repository.project_root.parent / "verify"
    )
    assert outcome == NotesWriteOutcome.PUSHED
    assert (
        (checkout / NOTES_FILE).read_text(encoding="utf-8"),
        (checkout / RACING_FILE).read_text(encoding="utf-8"),
    ) == ("- the edit\n", "- race 1\n")


def test_a_push_rejected_every_time_is_refused(notes_repository):
    """A push rejected every time is refused."""
    edit = RacedEdit(repository=notes_repository, raced_applications=2)
    writer = NotesBranchWriter(branch=notes_branch(notes_repository), push_attempts=2)

    with pytest.raises(NotesPushRejectedError) as raised:
        writer.write(edit=edit, message="Save notes")

    assert raised.value.attempts == writer.push_attempts


def test_a_refused_push_reports_what_git_printed(notes_repository):
    """
    The error carries the remote's refusal, which names why the push failed.
    """
    refusal = "pushes to this repository are refused for this credential"
    remote = notes_repository.notes_remote_path
    shutil.copy(DatasetLocation.MESSAGE_REFUSING_HOOK, remote / "hooks" / "pre-receive")
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION, "refusal.message", refusal, cwd=remote
    )

    with pytest.raises(NotesPushRejectedError) as raised:
        write_a_note(notes_repository)

    printed_lines = [
        line.rstrip() for line in raised.value.push_error_output.splitlines()
    ]
    assert f"remote: {refusal}" in printed_lines
    assert raised.value.push_error_output in raised.value.error_message()


# %% the worktree the notes are written in


def test_a_notes_worktree_keeps_the_network_timeout_of_its_checkout(tmp_path: Path):
    """
    A push from the worktree stops at the limit the checkout's runner has, and a
    checkout without one has none.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=a",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=a@b",
        GitSubcommand.COMMIT,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "x",
    )
    git.run(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES,
        SymbolicReference.HEAD,
    )
    limited = GitCommandRunner.build_with_network_timeout(working_directory=tmp_path)

    with ScratchWorktree(git=limited) as limited_worktree:
        limited_timeout = limited_worktree.silence_limit
    with ScratchWorktree(git=git) as unlimited_worktree:
        unlimited_timeout = unlimited_worktree.silence_limit

    assert (limited_timeout, unlimited_timeout) == (NETWORK_TIMEOUT, None)


def test_a_notes_worktree_git_refuses_leaves_no_directory_behind(
    notes_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A worktree that is never entered is never exited, so entering it cleans up itself.
    """
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", temporary_directory.as_posix())
    worktree = ScratchWorktree(
        git=notes_branch(notes_repository).git,
        revision=UnresolvedRevision(expression="no-such-commit"),
    )

    with pytest.raises(GitCommandFailed), worktree:
        pass

    assert list(temporary_directory.iterdir()) == []


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("is_linked", [True, False])
def test_a_temporary_worktree_works_in_its_own_repository(
    notes_repository: ScratchRepository, start: GitStart, is_linked: bool
):
    """
    Whatever git's environment names.
    """
    checkout = notes_repository.project_root
    if is_linked:
        checkout = add_linked_worktree(checkout=checkout, branch="linked")
    git = GitCommandRunner(working_directory=checkout)
    (checkout / "staged-file").touch()
    git.run(GitSubcommand.ADD, "staged-file")
    before = CheckoutState.read(checkout=checkout)
    path = PurePosixPath("a-note.md")

    with start.start_this_process(checkout=checkout):
        outcome = NotesBranchWriter(
            branch=PersonalNotesBranch.from_clone(git=git, environment={})
        ).write(edit=NotesFileChanges(changes={path: "a note\n"}), message="Add a note")

    assert outcome is NotesWriteOutcome.PUSHED
    assert GitCommandRunner(working_directory=notes_repository.notes_remote_path).run(
        GitSubcommand.DIFF_TREE,
        GitOption.RECURSIVE,
        GitOption.NAME_ONLY,
        f"{ScratchBranch.PERSONAL_NOTES}~1",
        ScratchBranch.PERSONAL_NOTES,
    ) == str(path)
    assert CheckoutState.read(checkout=checkout) == before


# %% saves a hook of the project starts during a push


def note_saving_command(*, text: str) -> tuple[str, ...]:
    """
    :param text: What to save as :data:`NOTES_FILE`.
    :return: The command that saves it to the notes branch.
    """
    return (
        *(sys.executable, DatasetLocation.NOTE_SAVING_SCRIPT.as_posix()),
        *(NOTES_FILE.as_posix(), text),
    )


def variables_of_a_saving_hook(
    repository: ScratchRepository, *, text: str
) -> dict[str, str]:
    """
    Give the project a hook that saves a note before every push.

    :param repository: The project.
    :param text: What the hook saves as :data:`NOTES_FILE`.
    :return: The variables the hook reads.
    """
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.SCRIPT_RUNNING_HOOK
    )
    program, *arguments = note_saving_command(text=text)
    return {
        ScriptRunningHookVariable.SCRIPT: program,
        ScriptRunningHookVariable.ARGUMENTS: "\n".join(arguments),
    }


def saved_note(repository: ScratchRepository) -> str:
    """
    :param repository: The project.
    :return: What the notes branch holds as :data:`NOTES_FILE`.
    """
    return GitCommandRunner(working_directory=repository.notes_remote_path).run(
        GitSubcommand.SHOW, f"{ScratchBranch.PERSONAL_NOTES}:{NOTES_FILE}"
    )


def test_a_save_in_the_pre_push_hook_saves_once(notes_repository: ScratchRepository):
    """
    The save's own push runs the hook as well, and the user's push goes through.
    """
    commits_before = notes_commit_count(notes_repository)
    variables = variables_of_a_saving_hook(notes_repository, text="- saved")

    result = subprocess.run(
        [
            *(
                LocatedProgram.GIT,
                RemoteSubcommand.PUSH,
                GitOption.QUIET,
                notes_repository.notes_remote_path.as_posix(),
            ),
            f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/pushed",
        ],
        cwd=notes_repository.project_root,
        capture_output=True,
        encoding="utf-8",
        env=notes_repository.runner_environment(**variables),
    )

    assert result.returncode == 0, result.stderr
    assert saved_note(notes_repository) == "- saved"
    assert notes_commit_count(notes_repository) == commits_before + 1


def test_the_later_version_a_hook_saves_of_a_file_is_kept(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A notes save started during a notes push is saved too, and the push then does not
    replace it.
    """
    for name, value in variables_of_a_saving_hook(
        notes_repository, text="- the later version"
    ).items():
        monkeypatch.setenv(name, value)

    with pytest.raises(NotesPushRejectedError):
        NotesBranchWriter(branch=notes_branch(notes_repository)).write(
            edit=NotesFileChanges(changes={NOTES_FILE: "- the earlier version"}),
            message="Save notes",
        )

    assert saved_note(notes_repository) == "- the later version"


@pytest.mark.parametrize(
    ("meanwhile", "outcome"),
    [
        (SaveDuringPush.ITS_OWN_COMMIT, NotesWriteOutcome.PUSHED),
        (SaveDuringPush.ITS_OWN_COMMIT_THEN_REPLACED, NotesWriteOutcome.PUSHED),
        (SaveDuringPush.THE_SAME_CONTENT, NotesWriteOutcome.UNCHANGED),
    ],
)
def test_a_write_the_branch_holds_tells_whether_its_own_push_brought_it(
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    meanwhile: SaveDuringPush,
    outcome: NotesWriteOutcome,
):
    """
    A push git reports refused is no refusal where the branch has the commit.
    """
    run_during_the_next_push(
        notes_repository,
        monkeypatch,
        command=meanwhile.command_pushing_it(repository=notes_repository),
    )

    assert write_a_note(notes_repository) is outcome


def test_a_write_nobody_can_look_for_after_its_push_is_not_said_to_have_failed(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The commit arrived, and the error names it, so it can be looked for later.
    """
    lost = LostNotesRemote.lose_during_the_next_push(
        repository=notes_repository, monkeypatch=monkeypatch
    )

    with pytest.raises(NotesPushUnconfirmedError) as raised:
        write_a_note(notes_repository)

    lost.find_again()
    assert raised.value == NotesPushUnconfirmedError(
        branch=ScratchBranch.PERSONAL_NOTES,
        remote=str(lost.remote),
        commit=GitCommandRunner(working_directory=lost.remote).commit_at(
            revision=UnresolvedRevision(expression=ScratchBranch.PERSONAL_NOTES)
        ),
    )


def test_a_save_a_hook_left_running_is_saved_after_the_push(
    notes_repository: ScratchRepository,
):
    """
    It saves what it is given, whatever the push had saved of the file, and the push had
    run the project's hook.
    """
    hook_start = RecordedHookStart.install_recorder(
        repository=notes_repository, hook=GitHook.PRE_PUSH
    )
    NotesBranchWriter(branch=notes_branch(notes_repository)).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- the push's"}),
        message="Save notes",
    )

    result = hook_start.run_afterwards(*note_saving_command(text="- a later one"))

    assert result.returncode == 0, result.stderr
    assert saved_note(notes_repository) == "- a later one"
