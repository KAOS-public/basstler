"""
Tests for personal_notes/branch.py: finding, fetching and writing the personal-notes
branch.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.personal_notes.exceptions import (
    NotesBranchMissingError,
    NotesPushRejectedError,
    NotesRepositoryNotReachedError,
    PointerNotFollowedError,
    PointerToNoOtherRepositoryError,
    UnsafeNotesPathError,
)
from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.personal_notes.branch import (
    NOTES_REPOSITORY_POINTER_KEY,
    NotesBranchWriter,
    NotesEdit,
    NotesFileChanges,
    NotesWriteOutcome,
    PersonalNotesBranch,
    PersonalNotesLocation,
    ScratchWorktree,
)
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import ConfigurationVariable
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.scratch_repository import (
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
    return PersonalNotesBranch(
        location=PersonalNotesLocation.resolve(
            project_root=repository.project_root, environment={}
        ),
        git=GitCommandRunner(working_directory=repository.project_root),
    )


def notes_commit_count(repository: ScratchRepository) -> int:
    """
    :return: How many commits the notes remote's branch holds.
    """
    return int(
        GitCommandRunner(working_directory=repository.notes_remote_path).run(
            "rev-list", "--count", ScratchBranch.PERSONAL_NOTES
        )
    )


# %% where the notes live


def test_the_location_reads_the_configured_remote(notes_repository):
    """The location reads the configured remote."""
    location = PersonalNotesLocation.resolve(
        project_root=notes_repository.project_root, environment={}
    )
    assert location == PersonalNotesLocation(
        remote=str(notes_repository.notes_remote_path),
        branch=PersonalNotesSetting.BRANCH.default,
        notes_path=PersonalNotesSetting.PATH.default,
    )


# %% fetching


def test_fetching_reports_the_configured_remote(notes_repository):
    """Fetching reports the configured remote."""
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
            commit=FetchedBranchReference.PERSONAL_NOTES, path=str(NOTES_FILE)
        )
        == "second"
    )


def test_fetching_falls_back_to_the_current_branchs_upstream(notes_repository):
    """Fetching falls back to the current branchs upstream."""
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    notes_repository.run_git(
        "remote", "add", "fork", str(notes_repository.notes_remote_path)
    )
    notes_repository.run_git("push", "--quiet", "fork", ScratchBranch.WORK)
    notes_repository.run_git(
        "branch", "--quiet", "--set-upstream-to", f"fork/{ScratchBranch.WORK}"
    )

    assert notes_branch(notes_repository).fetch() == "fork"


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
        "remote",
        "set-url",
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


def advance_notes(repository: ScratchRepository) -> str:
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
    notes_repository.run_git("checkout", "--quiet", "-b", "a-branch-without-upstream")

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
    git.run("update-ref", FetchedBranchReference.PERSONAL_NOTES, "HEAD")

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
        "fetch",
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


def test_fetching_a_missing_branch_names_every_remote_tried(notes_repository):
    """Fetching a missing branch names every remote tried."""
    empty_remote = initialize_bare_repository(
        notes_repository.project_root.parent / "empty.git"
    )
    notes_repository.resolve_notes_remote_to(remote=empty_remote)
    with pytest.raises(NotesBranchMissingError) as raised:
        notes_branch(notes_repository).fetch()
    assert raised.value.attempted_remotes == (str(empty_remote),)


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
        git("remote", "add", self.name, str(address))
        git("push", "--quiet", self.name, f"HEAD:refs/heads/{ScratchBranch.WORK}")
        git("push", "--quiet", self.name, ScratchBranch.PERSONAL_NOTES)
        git("fetch", "--quiet", self.name)
        git(
            *("branch", "--quiet", "--set-upstream-to"),
            f"{self.name}/{ScratchBranch.WORK}",
        )

    def notes_commit(self) -> str:
        """
        :return: The commit of the remote's notes branch.
        """
        return self.repository.run_git(
            "ls-remote", self.name, f"refs/heads/{ScratchBranch.PERSONAL_NOTES}"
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


def publish_pointer(repository: ScratchRepository, *, notes_repository: Path) -> None:
    """
    Leave only a pointer on ``origin``'s notes branch, and nothing else naming where the
    notes are kept.

    :param repository: The clone.
    :param notes_repository: What the pointer names.
    """
    repository.run_git("config", "--unset", PersonalNotesSetting.REMOTE.git_config_key)
    repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                repository.notes_repository_pointer(repository=str(notes_repository))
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
    publish_pointer(
        notes_repository, notes_repository=notes_repository.notes_remote_path
    )
    if a_setting_names_a_missing_remote:
        notes_repository.run_git(
            "push", "--quiet", "--set-upstream", "origin", ScratchBranch.WORK
        )
        notes_repository.resolve_notes_remote_to(remote=Path("no-such-remote"))

    with pytest.raises(PointerNotFollowedError) as raised:
        write_a_note(notes_repository)

    assert raised.value.remote == str(notes_repository.notes_remote_path)


@pytest.mark.parametrize("origin_is_named_in_git_config", [True, False])
def test_notes_are_saved_beside_a_pointer_that_moves_them_nowhere(
    notes_repository, origin_is_named_in_git_config: bool
):
    """
    Git config wins over the pointer, and a pointer naming its own repository is none.
    """
    publish_pointer(
        notes_repository, notes_repository=notes_repository.notes_remote_path
    )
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
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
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
        *("push", "--quiet", "origin"), f":refs/heads/{ScratchBranch.PERSONAL_NOTES}"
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
    publish_pointer(repository, notes_repository=repository.notes_remote_path)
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
    publish_pointer(
        notes_repository, notes_repository=notes_repository.notes_remote_path
    )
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


def test_a_write_reads_one_commit_whatever_another_session_fetches(notes_repository):
    """
    The commit it was handed stays the one it edits.
    """
    branch = notes_branch(notes_repository)
    fetched = branch.fetch_to_save()

    notes_repository.run_git(
        "update-ref", FetchedBranchReference.PERSONAL_NOTES, ScratchBranch.WORK
    )

    with ScratchWorktree(git=branch.git, commit=fetched.commit) as worktree:
        assert worktree.commit_at(reference="HEAD") == fetched.commit


def test_origin_named_in_the_environment_is_saved_to_beside_its_pointer(
    notes_repository,
):
    """
    What names ``origin`` wins over the pointer, as it does for the hooks.
    """
    publish_pointer(
        notes_repository, notes_repository=notes_repository.notes_remote_path
    )
    branch = replace(
        notes_branch(notes_repository),
        location=PersonalNotesLocation.resolve(
            project_root=notes_repository.project_root,
            environment={PersonalNotesSetting.REMOTE.environment_variable: "origin"},
        ),
    )

    assert branch.fetch_to_save().remote == "origin"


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
    worktrees_before = notes_repository.run_git("worktree", "list").stdout
    NotesBranchWriter(branch=notes_branch(notes_repository)).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )
    assert notes_repository.run_git("worktree", "list").stdout == worktrees_before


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


# %% the worktree the notes are written in


def test_a_notes_worktree_keeps_the_network_timeout_of_its_checkout(tmp_path: Path):
    """
    A push from the worktree stops at the limit the checkout's runner has, and a
    checkout without one has none.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run(
        "-c",
        "user.name=a",
        "-c",
        "user.email=a@b",
        "commit",
        "--allow-empty",
        "-m",
        "x",
    )
    git.run("update-ref", FetchedBranchReference.PERSONAL_NOTES, "HEAD")
    limited = GitCommandRunner.build_with_network_timeout(working_directory=tmp_path)

    with ScratchWorktree(git=limited) as limited_worktree:
        limited_timeout = limited_worktree.network_timeout
    with ScratchWorktree(git=git) as unlimited_worktree:
        unlimited_timeout = unlimited_worktree.network_timeout

    assert (limited_timeout, unlimited_timeout) == (NETWORK_TIMEOUT, None)
