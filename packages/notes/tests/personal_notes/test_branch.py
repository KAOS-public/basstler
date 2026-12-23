"""
Tests for personal_notes/branch.py: writing the personal-notes branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

from basstler.personal_notes.exceptions import (
    NotesPushRejectedError,
    UnsafeNotesPathError,
)
from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandRunner, RemoteSubcommand
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.locations import RepositoryStateLocation
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesFileChanges,
    NotesWriteOutcome,
    ScratchWorktree,
)
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.shell_configuration import FetchedBranchReference
from basstler.text_file import TextFile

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
    return PersonalNotesBranch.from_clone(
        git=GitCommandRunner(working_directory=repository.project_root), environment={}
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


def test_a_write_to_notes_fetched_before_goes_to_the_remote_that_served_them(
    notes_repository, tmp_path
):
    """
    The configured remote has no notes, so they came from the current branch's own.
    """
    configured_remote = initialize_bare_repository(tmp_path / "configured.git")
    notes_repository.resolve_notes_remote_to(remote=configured_remote)
    notes_repository.track_notes_on_fork()
    branch = notes_branch(notes_repository)
    branch.fetch()

    NotesBranchWriter(branch=branch, has_fetched_notes=True).write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- another rule\n"}),
        message="Save notes",
    )

    assert notes_repository.published_file(path=NOTES_FILE) == "- another rule\n"
    assert GitCommandRunner(working_directory=configured_remote).run("branch") == ""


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


def test_writing_unchanged_content_pushes_nothing(notes_repository):
    """Writing unchanged content pushes nothing."""
    commits_before = notes_commit_count(notes_repository)
    writer = NotesBranchWriter(branch=notes_branch(notes_repository))
    outcome = writer.write(
        edit=NotesFileChanges(changes={NOTES_FILE: "- a rule\n"}), message="Save notes"
    )
    assert outcome == NotesWriteOutcome.UNCHANGED
    assert notes_commit_count(notes_repository) == commits_before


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
