"""
Integration tests for saving what two sessions both changed: save-personal-notes.sh and
save-pr-progress.sh, run after the real session-start.sh against a local bare repository
standing in for the notes remote.
"""

from __future__ import annotations

import os
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

from basstler.locations import (
    FileSuffix,
    PluginLocation,
    ProjectLocation,
    WorktreeStateLocation,
)
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    FileMode,
    SaveMeanwhileStubVariable,
    SearchPathVariable,
)
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.executable_stubs import (
    NEEDS_EXECUTABLE_BIT,
    NEEDS_REFUSED_READING,
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository

# %% what a session saves


@dataclass(frozen=True)
class SavedSection:
    """
    A section of the local instructions a session edits and saves.
    """

    section: ClaudeLocalSection
    """
    The section holding the text.
    """

    saving_script: str
    """
    The hook script that saves it.
    """

    saved_path: PurePosixPath
    """
    Where the notes branch keeps it.
    """

    def start_session(self, repository: ScratchRepository) -> None:
        """
        Run session-start.sh, which reads the section from the notes branch.

        :param repository: The repository the session works in.
        """
        session_start = repository.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        assert session_start.returncode == 0, session_start.stderr

    def text(self, repository: ScratchRepository) -> str:
        """
        :param repository: The repository the session works in.
        :return: The section as the local instructions hold it.
        """
        return self.section.within(text=self.local_instructions(repository).read())

    def edit(self, repository: ScratchRepository, text: str) -> None:
        """
        :param repository: The repository the session works in.
        :param text: What the section holds from now on.
        """
        local_instructions = self.local_instructions(repository)
        local_instructions.write(
            text=local_instructions.read().replace(
                self.section.around(content=self.text(repository)),
                self.section.around(content=text),
            )
        )

    @staticmethod
    def local_instructions(repository: ScratchRepository) -> TextFile:
        """
        :param repository: The repository the session works in.
        :return: Its local instructions.
        """
        return TextFile(
            path=repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
        )

    def save(
        self, repository: ScratchRepository, *arguments: str, **environment: str
    ) -> subprocess.CompletedProcess[str]:
        """
        :param repository: The repository the session works in.
        :param arguments: The arguments of the saving script.
        :param environment: Variables to set for this save.
        :return: The finished save.
        """
        return repository.run_hook_script(
            *arguments, script_name=self.saving_script, **environment
        )

    def save_from_another_session(
        self, repository: ScratchRepository, text: str
    ) -> None:
        """
        :param repository: The repository whose notes branch the other session saves to.
        :param text: What it saves.
        """
        repository.update_notes_branch_file(relative_path=self.saved_path, content=text)

    def saved(self, repository: ScratchRepository) -> str:
        """
        :param repository: The repository whose notes branch to read.
        :return: What the notes branch holds.
        """
        return repository.run_git(
            "show",
            f"{ScratchBranch.PERSONAL_NOTES}:{self.saved_path.as_posix()}",
            cwd=repository.notes_remote_path,
        ).stdout


NOTES = SavedSection(
    section=ClaudeLocalSection.PERSONAL_NOTES,
    saving_script=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name,
    saved_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT,
)
"""
The personal notes.
"""

PROGRESS = SavedSection(
    section=ClaudeLocalSection.PULL_REQUEST_PROGRESS,
    saving_script="save-pr-progress.sh",
    saved_path=PersonalNotesPath.PULL_REQUEST_PROGRESS
    / f"{ScratchBranch.WORK}{FileSuffix.MARKDOWN}",
)
"""
The progress of the checked-out branch.
"""

either_section = pytest.mark.parametrize(
    "document",
    [NOTES, PROGRESS],
    ids=[NOTES.section.value, PROGRESS.section.value],
)
"""
Runs a test for the notes and for the progress.
"""

FIRST, MIDDLE, LAST = "- First.\n", "- Second.\n- Third.\n", "- Last.\n"
"""
The lines both sessions read.
"""

NOTHING_SAVED = "Nothing was saved"
"""
What a save that stopped says first.
"""


# %% the scratch layout


@pytest.fixture
def two_session_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying session-start.sh, both saving scripts and the package
    they run, whose notes branch holds neither notes nor progress.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to start a session in.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        NOTES.saving_script,
        PROGRESS.saving_script,
    )
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file()}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


# %% changes to different lines


@either_section
def test_changes_of_two_sessions_to_different_lines_are_both_kept(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    A save keeps what another session saved since this one read the section, on the
    branch and in the local instructions.
    """
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    document.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")

    saving = document.save(two_session_repository)

    both = "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert saving.returncode == 0, saving.stderr
    assert document.saved(two_session_repository) == both
    assert document.text(two_session_repository) == both


@either_section
def test_a_change_after_the_sessions_own_save_is_kept(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    A second save of one session compares with its first, not with what the session
    start read.
    """
    document.save_from_another_session(two_session_repository, "- Read.\n")
    document.start_session(two_session_repository)
    document.edit(two_session_repository, FIRST + MIDDLE + LAST)
    assert document.save(two_session_repository).returncode == 0
    document.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")

    saving = document.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert (
        document.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    )


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
@either_section
def test_a_change_another_session_saves_during_a_save_is_kept(
    two_session_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    document: SavedSection,
):
    """
    The save that lost the race is refused, and goes through when it is run again.
    """
    notes_repository = two_session_repository.notes_remote_path
    reference = f"refs/heads/{ScratchBranch.PERSONAL_NOTES}"
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    commit_read = two_session_repository.run_git(
        "rev-parse", reference, cwd=notes_repository
    ).stdout.strip()
    theirs = "- Theirs.\n" + MIDDLE + LAST
    document.save_from_another_session(two_session_repository, theirs)
    commit_saved_meanwhile = two_session_repository.run_git(
        "rev-parse", reference, cwd=notes_repository
    ).stdout.strip()
    two_session_repository.run_git(
        "update-ref", reference, commit_read, cwd=notes_repository
    )
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    stub_bin.install(executable_name="git", stub_name="git_with_a_save_meanwhile")

    refused = document.save(
        two_session_repository,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            SaveMeanwhileStubVariable.NOTES_REPOSITORY: str(notes_repository),
            SaveMeanwhileStubVariable.NOTES_REFERENCE: reference,
            SaveMeanwhileStubVariable.COMMIT_SAVED_MEANWHILE: commit_saved_meanwhile,
            SaveMeanwhileStubVariable.FETCHED_NOTES_REFERENCE: "refs/basstler/personal-notes",
        },
    )
    left_on_the_branch = document.saved(two_session_repository)
    saving = document.save(two_session_repository)

    assert refused.returncode != 0
    assert left_on_the_branch == theirs
    assert saving.returncode == 0, saving.stderr
    assert (
        document.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    )


# %% changes to the same line


@either_section
def test_changes_to_the_same_line_are_saved_only_once_joined(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    Where both sessions changed a line, nothing is saved and the section holds both
    versions, until the session has joined them.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.save_from_another_session(two_session_repository, "- Theirs.\n")
    document.edit(two_session_repository, "- Ours.\n")

    stopped = document.save(two_session_repository)
    shown = document.text(two_session_repository).splitlines()
    stopped_again = document.save(two_session_repository)
    left_on_the_branch = document.saved(two_session_repository)
    document.edit(two_session_repository, "- Ours and theirs.\n")
    saving = document.save(two_session_repository)

    assert (stopped.returncode, stopped_again.returncode) == (1, 1)
    assert [line for line in shown if line.startswith("- ")] == [
        "- Ours.",
        "- Theirs.",
    ]
    assert left_on_the_branch == "- Theirs.\n"
    assert saving.returncode == 0, saving.stderr
    assert document.saved(two_session_repository) == "- Ours and theirs.\n"


def test_both_versions_of_a_line_outlive_the_next_session_start(
    two_session_repository: ScratchRepository,
):
    """
    This session's version is on no branch yet, so a copy of the file that holds it is
    kept when the session start writes the file anew.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(two_session_repository, "- Theirs.\n")
    NOTES.edit(two_session_repository, "- Ours.\n")
    stopped = NOTES.save(two_session_repository)
    unsaved = NOTES.local_instructions(two_session_repository).read()

    NOTES.start_session(two_session_repository)

    (copy,) = (
        two_session_repository.project_root
        / ".git"
        / WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
    ).iterdir()
    assert stopped.returncode == 1
    assert "- Ours.\n" in unsaved
    assert TextFile(path=copy).read() == unsaved
    assert NOTES.text(two_session_repository) == "- Theirs.\n"


def test_the_two_versions_are_shown_alike_whatever_conflicts_git_is_set_to_show(
    two_session_repository: ScratchRepository,
):
    """
    A setting that also shows the text both started from would add a line the check for
    unjoined versions does not know.
    """
    shown = []
    for style in ("merge", "diff3"):
        two_session_repository.run_git("config", "merge.conflictStyle", style)
        NOTES.save_from_another_session(two_session_repository, FIRST)
        NOTES.start_session(two_session_repository)
        NOTES.save_from_another_session(two_session_repository, "- Theirs.\n")
        NOTES.edit(two_session_repository, "- Ours.\n")
        assert NOTES.save(two_session_repository).returncode == 1
        shown.append(NOTES.text(two_session_repository))

    assert shown[0] == shown[1]


def test_a_note_about_the_marker_of_a_version_is_saved(
    two_session_repository: ScratchRepository,
):
    """
    Only a line that is nothing but the marker stands for versions not joined yet.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST)
    NOTES.start_session(two_session_repository)
    note = "<<<<<<< this session is what a save writes above our version.\n"
    NOTES.edit(two_session_repository, note)

    saving = NOTES.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert NOTES.saved(two_session_repository) == note


# %% a file with other line endings


@either_section
def test_a_file_whose_every_line_ends_another_way_is_saved_and_merged(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    An editor may end every line with a carriage return too, which changes no text.
    """
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    document.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    path = document.local_instructions(two_session_repository).path
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    saving = document.save(two_session_repository)

    both = "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert saving.returncode == 0, saving.stderr
    assert document.saved(two_session_repository) == both
    assert document.text(two_session_repository) == both


# %% a file in another encoding


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_notes_that_are_no_utf_8_are_saved_and_merged(
    two_session_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    An editor may write another encoding, which macOS's text tools stop at.
    """
    ours, theirs = "- Un café.\n", "- Theirs.\n"
    NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(two_session_repository, theirs + MIDDLE + LAST)
    NOTES.edit(two_session_repository, FIRST + MIDDLE + ours)
    path = NOTES.local_instructions(two_session_repository).path
    path.write_bytes(path.read_bytes().replace(ours.encode(), ours.encode("latin-1")))
    for executable_name in ("awk", "grep"):
        stub_bin.install(
            executable_name=executable_name, stub_name="text_tool_of_macos"
        )

    saving = NOTES.save(
        two_session_repository,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    both = tmp_path / "both.md"
    both.write_bytes((theirs + MIDDLE + ours).encode("latin-1"))
    saved_blob = two_session_repository.run_git(
        "rev-parse",
        f"{ScratchBranch.PERSONAL_NOTES}:{NOTES.saved_path.as_posix()}",
        cwd=two_session_repository.notes_remote_path,
    )
    expected_blob = two_session_repository.run_git("hash-object", str(both))
    assert saving.returncode == 0, saving.stderr
    assert saved_blob.stdout == expected_blob.stdout
    assert both.read_bytes() in path.read_bytes()


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_two_versions_that_are_no_utf_8_are_not_saved_before_they_are_joined(
    two_session_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    The tool looking for them reads the file itself, not its standard input.
    """
    ours = "- Un café.\n"
    NOTES.save_from_another_session(two_session_repository, FIRST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(two_session_repository, "- Theirs.\n")
    NOTES.edit(two_session_repository, ours)
    path = NOTES.local_instructions(two_session_repository).path
    path.write_bytes(path.read_bytes().replace(ours.encode(), ours.encode("latin-1")))
    for executable_name in ("awk", "grep"):
        stub_bin.install(
            executable_name=executable_name, stub_name="text_tool_of_macos"
        )
    environment = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
    }

    stops = [NOTES.save(two_session_repository, **environment) for _ in range(2)]

    assert [stop.returncode for stop in stops] == [1, 1]
    assert NOTES.saved(two_session_repository) == "- Theirs.\n"


# %% a text that cannot be written, and one that is not a plain file


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
@pytest.mark.parametrize("executable_name", ["cp", "cat"])
def test_edits_outlive_a_disk_too_full_for_the_merged_text(
    two_session_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    executable_name: str,
):
    """
    They are on no branch yet, so the file is all that holds them.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    NOTES.start_session(two_session_repository)
    theirs = "- Theirs.\n" + MIDDLE + LAST
    NOTES.save_from_another_session(two_session_repository, theirs)
    NOTES.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    unsaved = NOTES.local_instructions(two_session_repository).read()
    stub_bin.install(executable_name=executable_name, stub_name="copying_on_full_disk")

    saving = NOTES.save(
        two_session_repository,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    assert saving.returncode != 0
    assert NOTES.local_instructions(two_session_repository).read() == unsaved
    assert NOTES.saved(two_session_repository) == theirs


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_progress_in_a_file_outlives_a_disk_too_full_for_the_merged_text(
    two_session_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The file named with ``--source`` is written the same way.
    """
    PROGRESS.save_from_another_session(two_session_repository, "- Theirs.\n")
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text="- Ours.\n")
    stub_bin.install(executable_name="cp", stub_name="copying_on_full_disk")

    saving = PROGRESS.save(
        two_session_repository,
        "--branch",
        ScratchBranch.WORK,
        "--source",
        source.path.as_posix(),
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    assert saving.returncode != 0
    assert source.read() == "- Ours.\n"


@NEEDS_EXECUTABLE_BIT
def test_a_merge_leaves_the_file_a_link_with_its_permissions(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    A person may keep the file elsewhere and link it into the project.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    NOTES.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    path = NOTES.local_instructions(two_session_repository).path
    kept_elsewhere = path.rename(tmp_path / "kept-elsewhere.md")
    kept_elsewhere.chmod(FileMode.EXECUTABLE)
    target = Path(os.path.relpath(kept_elsewhere, start=path.parent))
    path.symlink_to(target)

    saving = NOTES.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert path.readlink() == target
    assert stat.S_IMODE(kept_elsewhere.stat().st_mode) == FileMode.EXECUTABLE
    assert NOTES.text(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_a_save_killed_while_it_writes_leaves_nothing_to_commit(
    two_session_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The notes are private, and the project may be public.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    NOTES.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    listing = ("ls-files", "--others", "--exclude-standard")
    before = two_session_repository.run_git(*listing).stdout
    stub_bin.install(executable_name="mv", stub_name="killed_while_moving")

    saving = NOTES.save(
        two_session_repository,
        TMPDIR=tmp_path.as_posix(),
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    assert saving.returncode != 0
    assert two_session_repository.run_git(*listing).stdout == before


@NEEDS_REFUSED_READING
def test_a_directory_that_takes_no_file_stops_a_merging_save_and_is_named(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    The merged text cannot be written beside the file there.
    """
    PROGRESS.save_from_another_session(two_session_repository, "- Theirs.\n")
    directory = tmp_path / "read-only"
    directory.mkdir()
    source = TextFile(path=directory / "progress.md")
    source.write(text="- Ours.\n")
    directory.chmod(FileMode.READ_ONLY_DIRECTORY)

    saving = PROGRESS.save(
        two_session_repository,
        "--branch",
        ScratchBranch.WORK,
        "--source",
        source.path.as_posix(),
    )

    directory.chmod(FileMode.EXECUTABLE)
    assert saving.returncode == 1
    assert f"{NOTHING_SAVED}: '{source.path.as_posix()}'" in saving.stderr
    assert source.read() == "- Ours.\n"


# %% a text that cannot be read whole


@either_section
def test_a_text_holding_a_nul_byte_is_not_saved(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    Some tools end the line there, so the rest of it would be lost unseen.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, "- First.\0 Ours.\n")
    unsaved = document.local_instructions(two_session_repository).read()

    saving = document.save(two_session_repository)

    assert saving.returncode == 1
    assert saving.stderr.startswith(NOTHING_SAVED)
    assert document.saved(two_session_repository) == FIRST
    assert document.local_instructions(two_session_repository).read() == unsaved


@NEEDS_REFUSED_READING
@either_section
def test_a_save_that_may_not_read_the_file_names_the_permission(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    It cannot tell whether the file has the section.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    path = document.local_instructions(two_session_repository).path
    path.chmod(FileMode.UNREADABLE)

    saving = document.save(two_session_repository)

    path.chmod(FileMode.EXECUTABLE)
    assert saving.returncode == 1
    assert saving.stderr.startswith(f"{NOTHING_SAVED}: this session has no permission")


# %% a save this worktree cannot record


@either_section
def test_a_save_that_went_through_is_reported_though_it_cannot_be_recorded(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    The edits are on the notes branch by then.
    """
    document.save_from_another_session(two_session_repository, MIDDLE)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, FIRST)
    recorded = document.save(two_session_repository)
    references = two_session_repository.run_git(
        "for-each-ref", "--format=%(refname)", "refs/worktree/basstler/read-notes/"
    ).stdout.splitlines()
    for reference in references:
        lock = two_session_repository.project_root / ".git" / f"{reference}.lock"
        lock.touch()
    document.edit(two_session_repository, LAST)

    saving = document.save(two_session_repository)

    assert references
    assert saving.returncode == 0, saving.stderr
    assert saving.stdout == recorded.stdout
    assert any(reference in saving.stderr for reference in references)
    assert document.saved(two_session_repository) == LAST


@either_section
def test_a_merge_that_cannot_be_recorded_says_what_to_do_and_goes_through_after_it(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    Both sessions' changes are in the local instructions by then.
    """
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    theirs = "- Theirs.\n" + MIDDLE + LAST
    document.save_from_another_session(two_session_repository, theirs)
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    references = two_session_repository.run_git(
        "for-each-ref", "--format=%(refname)", "refs/worktree/basstler/read-notes/"
    ).stdout.splitlines()
    locks = [
        two_session_repository.project_root / ".git" / f"{reference}.lock"
        for reference in references
    ]
    for lock in locks:
        lock.touch()

    stopped = document.save(two_session_repository)
    left_on_the_branch = document.saved(two_session_repository)
    for lock in locks:
        lock.unlink()
    saving = document.save(two_session_repository)

    both = "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert stopped.returncode == 1
    assert NOTHING_SAVED in stopped.stderr
    assert left_on_the_branch == theirs
    assert saving.returncode == 0, saving.stderr
    assert document.saved(two_session_repository) == both


# %% scripts updated since the session started


def keep_records_as_versions_before(repository: ScratchRepository) -> None:
    """
    Turn the records of what was read into those of the versions that kept one for the
    section and the file.

    :param repository: The repository whose session start wrote the records.
    """
    records = "refs/worktree/basstler/read-notes/"
    listed = repository.run_git(
        "for-each-ref", "--format=%(refname) %(objectname)", records
    ).stdout.splitlines()
    for reference, text in map(str.split, listed):
        repository.run_git("update-ref", "-d", reference)
        repository.run_git(
            "update-ref", f"{records}{PurePosixPath(reference).name}", text
        )


@either_section
def test_a_save_after_an_update_of_the_scripts_knows_what_was_read(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    The session started with the earlier scripts, and both sessions' changes are kept.
    """
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    keep_records_as_versions_before(two_session_repository)
    document.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")

    saving = document.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert (
        document.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    )


def test_progress_from_a_file_after_an_update_of_the_scripts_knows_what_was_read(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    The one record of the earlier scripts stands for the file too.
    """
    PROGRESS.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    PROGRESS.start_session(two_session_repository)
    keep_records_as_versions_before(two_session_repository)
    PROGRESS.save_from_another_session(
        two_session_repository, "- Theirs.\n" + MIDDLE + LAST
    )
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text=FIRST + MIDDLE + "- Ours.\n")

    saving = PROGRESS.save(
        two_session_repository,
        *("--branch", ScratchBranch.WORK, "--source", source.path.as_posix()),
    )

    assert saving.returncode == 0, saving.stderr
    assert (
        PROGRESS.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    )


# %% notes written without the section


def test_a_file_written_anew_after_the_session_start_does_not_replace_the_notes(
    two_session_repository: ScratchRepository,
):
    """
    That the session start read the notes says nothing about a file without them.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST)
    NOTES.start_session(two_session_repository)
    NOTES.local_instructions(two_session_repository).write(text="- A quick note.\n")

    saving = NOTES.save(two_session_repository)

    assert saving.returncode == 1
    assert NOTES.saved(two_session_repository) == FIRST


# %% progress from a file


@pytest.mark.parametrize(
    "ending",
    [pytest.param("", id="no last line break"), pytest.param("\r\n", id="CRLF")],
)
@pytest.mark.parametrize("converted_by_git", ["false", "true"])
def test_a_second_save_from_a_file_is_no_change_of_another_session(
    two_session_repository: ScratchRepository,
    tmp_path: Path,
    ending: str,
    converted_by_git: str,
):
    """
    Another line ending makes no other text, so the file is saved and left as it is.
    """
    two_session_repository.run_git("config", "core.autocrlf", converted_by_git)
    source = TextFile(path=tmp_path / "progress.md")
    arguments = ("--branch", ScratchBranch.WORK, "--source", source.path.as_posix())
    source.write(text=f"- Plan.{ending}")
    first = PROGRESS.save(two_session_repository, *arguments)
    latest = f"- Done.{ending}"
    source.write(text=latest)

    second = PROGRESS.save(two_session_repository, *arguments)

    assert (first.returncode, second.returncode) == (0, 0), second.stderr
    assert source.path.read_bytes().decode() == latest
    assert PROGRESS.saved(two_session_repository) == "- Done.\n"


# %% progress the session never read


def test_the_note_that_no_progress_is_recorded_never_replaces_saved_progress(
    two_session_repository: ScratchRepository,
):
    """
    A session that found no progress and wrote none takes over the progress another
    session saved.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.save_from_another_session(two_session_repository, FIRST)

    saving = PROGRESS.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(two_session_repository) == FIRST
    assert PROGRESS.text(two_session_repository) == FIRST


def test_progress_from_a_file_never_replaces_progress_this_clone_has_not_read(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    The first save from a file stops at progress another clone saved, and leaves both
    versions in the file.
    """
    PROGRESS.save_from_another_session(two_session_repository, "- Theirs.\n")
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text="- Ours.\n")
    arguments = ("--branch", ScratchBranch.WORK, "--source", source.path.as_posix())

    stopped = PROGRESS.save(two_session_repository, *arguments)
    shown = source.read().splitlines()
    left_on_the_branch = PROGRESS.saved(two_session_repository)
    source.write(text="- Ours, knowing theirs.\n")
    saving = PROGRESS.save(two_session_repository, *arguments)

    assert stopped.returncode == 1
    assert [line for line in shown if line.startswith("- ")] == [
        "- Ours.",
        "- Theirs.",
    ]
    assert left_on_the_branch == "- Theirs.\n"
    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(two_session_repository) == "- Ours, knowing theirs.\n"


def test_progress_saved_from_a_file_is_not_replaced_unseen_from_the_section(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    The section still holds the older progress, so saving it stops where both changed.
    """
    PROGRESS.save_from_another_session(two_session_repository, FIRST)
    PROGRESS.start_session(two_session_repository)
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text="- From the file.\n")
    from_the_file = PROGRESS.save(
        two_session_repository,
        *("--branch", ScratchBranch.WORK, "--source", source.path.as_posix()),
    )
    PROGRESS.edit(two_session_repository, "- From the section.\n")

    stopped = PROGRESS.save(two_session_repository)

    assert from_the_file.returncode == 0, from_the_file.stderr
    assert stopped.returncode == 1
    assert PROGRESS.saved(two_session_repository) == "- From the file.\n"


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_a_line_with_a_nul_byte_on_the_branch_is_kept_by_a_merge(
    two_session_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    Only the byte itself is left out, which some versions of awk end the line at.
    """
    NOTES.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    NOTES.start_session(two_session_repository)
    NOTES.save_from_another_session(
        two_session_repository, "- Theirs\0 to its end.\n" + MIDDLE + LAST
    )
    NOTES.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    stub_bin.install(executable_name="awk", stub_name="awk_cutting_at_nul")

    saving = NOTES.save(
        two_session_repository,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    assert saving.returncode == 0, saving.stderr
    assert (
        NOTES.saved(two_session_repository)
        == "- Theirs to its end.\n" + MIDDLE + "- Ours.\n"
    )
