"""
Integration tests for saving what two sessions both changed: save-personal-notes.sh and
save-pr-progress.sh, run after the real session-start.sh against a local bare repository
standing in for the notes remote.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

from basstler.bash import Bash
from basstler.locations import (
    FileSuffix,
    PluginLocation,
    ProjectLocation,
    WorktreeStateLocation,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    MeanwhileHookVariable,
    SearchPathVariable,
)
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, PersonalNotesPath
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitHook,
    ScratchRepository,
)

from .test_refused_pushes import (
    commit_of_another_writer,
    refuse_first_pushes,
    run_while_another_writer_saves,
)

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


@either_section
def test_a_line_another_session_saves_meanwhile_is_left_to_join(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    Both versions are kept too where the other session saves between this save's fetch
    and its push.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, "- Ours.\n")

    stopped = run_while_another_writer_saves(
        two_session_repository,
        script_name=document.saving_script,
        saved_path=document.saved_path,
        content="- Theirs.\n",
    )

    shown = document.text(two_session_repository).splitlines()
    assert stopped.returncode == 1
    assert [line for line in shown if line.startswith("- ")] == [
        "- Ours.",
        "- Theirs.",
    ]
    assert document.saved(two_session_repository) == "- Theirs.\n"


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


# %% a session start while a save is under way


OTHER_BRANCH = "other"
"""
A branch with progress of its own.
"""

THEIR_FILE = PurePosixPath("their-file")
"""
A file of the notes branch no session here reads.
"""


def save_while(
    repository: ScratchRepository,
    document: SavedSection,
    *arguments: str,
    commands: Sequence[Sequence[str]],
) -> subprocess.CompletedProcess[str]:
    """
    Save while other commands run in the clone between the save's fetch and its first
    push. The saves after it run without them.

    :param repository: The repository the session works in.
    :param document: What it saves.
    :param arguments: The arguments of the saving script.
    :param commands: What runs, each as its words.
    :return: The finished save.
    """
    repository.run_git("config", "alias.meanwhile", alias_running(commands))
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.MEANWHILE_HOOK
    )
    return document.save(
        repository,
        *arguments,
        **{
            MeanwhileHookVariable.WORKTREE: repository.project_root.as_posix(),
            MeanwhileHookVariable.COMMAND: "meanwhile",
        },
    )


def alias_running(commands: Sequence[Sequence[str]]) -> str:
    """
    :param commands: Commands, each as its words.
    :return: The value of a git alias that runs them one after the other.
    """
    return "!" + " && ".join(map(shlex.join, commands))


def run_of(
    repository: ScratchRepository,
    script_name: str = PluginLocation.SESSION_START_SCRIPT.name,
) -> list[str]:
    """
    :param repository: The repository a hook script runs in.
    :param script_name: The script, which starts a session unless named.
    :return: The command that runs it there.
    """
    script = repository.plugin_root / PluginLocation.HOOKS.value.name / script_name
    return Bash.locate(environment=os.environ).command(script.as_posix())


def push_of(writer: Path) -> tuple[str, ...]:
    """
    :param writer: Another writer's clone, with a save committed.
    :return: The command that pushes it.
    """
    return ("git", "-C", writer.as_posix(), "push", "--quiet", "origin", "HEAD")


def save_through_a_session_start(
    repository: ScratchRepository,
    document: SavedSection,
    *,
    saved_path: PurePosixPath = THEIR_FILE,
    content: str = "theirs\n",
    branch: str = ScratchBranch.WORK,
) -> subprocess.CompletedProcess[str]:
    """
    Save while another writer gets ahead of the push, and a session starts in this clone
    before the save is made again.

    :param repository: The repository the session works in.
    :param document: What it saves.
    :param saved_path: The file of the notes branch the other writer changes.
    :param content: What it writes there.
    :param branch: The branch checked out for the new session.
    :return: The finished save.
    """
    writer = commit_of_another_writer(
        repository, saved_path=saved_path, content=content
    )
    return save_while(
        repository,
        document,
        commands=(
            push_of(writer),
            ("git", "checkout", "--quiet", branch),
            run_of(repository),
        ),
    )


@pytest.fixture
def edited_repository(two_session_repository: ScratchRepository) -> ScratchRepository:
    """
    A repository whose session read the same lines as notes and as progress, and has
    changed the last of each; another branch has progress of its own.
    """
    for document in (NOTES, PROGRESS):
        document.save_from_another_session(
            two_session_repository, FIRST + MIDDLE + LAST
        )
    two_session_repository.run_git("branch", OTHER_BRANCH)
    two_session_repository.update_notes_branch_file(
        relative_path=PROGRESS.saved_path.with_stem(OTHER_BRANCH),
        content="- Of the other branch.\n",
    )
    PROGRESS.start_session(two_session_repository)
    for document in (NOTES, PROGRESS):
        document.edit(two_session_repository, FIRST + MIDDLE + "- Ours.\n")
    return two_session_repository


@pytest.mark.parametrize("branch", [ScratchBranch.WORK, OTHER_BRANCH])
@either_section
def test_a_save_keeps_to_the_text_it_started_with(
    edited_repository: ScratchRepository, document: SavedSection, branch: str
):
    """
    A session start that puts another text in the section, as of another branch, changes
    nothing about what is saved.
    """
    saving = save_through_a_session_start(edited_repository, document, branch=branch)

    assert saving.returncode == 0, saving.stderr
    assert document.saved(edited_repository) == FIRST + MIDDLE + "- Ours.\n"


def test_a_save_leaves_the_section_of_another_branch_alone(
    edited_repository: ScratchRepository,
):
    """
    What is merged into one branch's progress is not written into the other's.
    """
    saving = save_through_a_session_start(
        edited_repository,
        PROGRESS,
        saved_path=PROGRESS.saved_path,
        content="- Theirs.\n" + MIDDLE + LAST,
        branch=OTHER_BRANCH,
    )

    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(edited_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert PROGRESS.text(edited_repository) == "- Of the other branch.\n"


@either_section
def test_a_session_start_during_a_save_loses_no_change_of_another_session(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    The save still compares with what its own text was read from, not with what the
    session start read since; and the next save keeps what this one saved.
    """
    both = "- Theirs.\n" + MIDDLE + "- Ours.\n"

    saving = save_through_a_session_start(
        edited_repository,
        document,
        saved_path=document.saved_path,
        content="- Theirs.\n" + MIDDLE + LAST,
    )
    saved = document.saved(edited_repository)
    saving_again = document.save(edited_repository)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving.stderr
    assert saved == both
    assert document.saved(edited_repository) == both
    assert document.text(edited_repository) == both


@either_section
def test_a_text_put_there_during_a_save_is_left_without_two_versions(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    Where both sessions changed a line, nothing is saved, and a copy the session start
    kept holds this session's version.
    """
    theirs = FIRST + MIDDLE + "- Theirs.\n"

    stopped = save_through_a_session_start(
        edited_repository, document, saved_path=document.saved_path, content=theirs
    )

    (copy,) = (
        edited_repository.project_root
        / ".git"
        / WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
    ).iterdir()
    assert stopped.returncode == 1
    assert document.saved(edited_repository) == theirs
    assert document.text(edited_repository) == theirs
    assert "- Ours.\n" in document.section.within(text=TextFile(path=copy).read())


@either_section
def test_a_text_a_session_start_puts_back_never_undoes_the_save_it_ran_during(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    The section then holds what was read before the edit, which nobody wrote since.
    """
    saving = save_while(
        edited_repository, document, commands=(run_of(edited_repository),)
    )
    replaced = document.text(edited_repository)
    saving_again = document.save(edited_repository)

    ours = FIRST + MIDDLE + "- Ours.\n"
    assert (saving.returncode, saving_again.returncode) == (0, 0), saving.stderr
    assert replaced == FIRST + MIDDLE + LAST
    assert document.saved(edited_repository) == ours
    assert document.text(edited_repository) == ours


@either_section
def test_a_text_replaced_before_a_save_could_read_it_is_not_taken_for_saved(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    A session start while the save still fetches stops it.
    """
    edited_repository.add_remote(
        name="notes", url=edited_repository.notes_remote_path.as_posix()
    )
    edited_repository.resolve_notes_remote_to(remote=Path("notes"))
    document.start_session(edited_repository)
    document.edit(edited_repository, FIRST + MIDDLE + "- Ours.\n")
    hook = edited_repository.project_root.parent / "during-the-fetch"
    shutil.copy(DatasetLocation.MEANWHILE_HOOK, hook)
    edited_repository.run_git(
        "config", "alias.meanwhile", alias_running((run_of(edited_repository),))
    )
    edited_repository.run_git(
        "config",
        "remote.notes.uploadpack",
        f"{shlex.quote(hook.as_posix())} > /dev/null && git upload-pack",
    )

    stopped = document.save(
        edited_repository,
        **{
            MeanwhileHookVariable.WORKTREE: edited_repository.project_root.as_posix(),
            MeanwhileHookVariable.COMMAND: "meanwhile",
        },
    )

    assert stopped.returncode == 1
    assert document.text(edited_repository) == FIRST + MIDDLE + LAST


# %% an edit while a save is under way


UNDONE = FIRST + MIDDLE + LAST
"""
What the session read, its own change taken back.
"""

NEIGHBOUR_CHANGED = FIRST + "- Second.\n- Third, ours too.\n- Ours.\n"
"""
The session's change and one on the line beside it.
"""

later_text = pytest.mark.parametrize(
    "later",
    [
        pytest.param(UNDONE, id="undone"),
        pytest.param(NEIGHBOUR_CHANGED, id="neighbour changed"),
    ],
)
"""
Runs a test for what the session makes of its text while the save is under way.
"""


def writing_of(
    repository: ScratchRepository, document: SavedSection, text: str
) -> tuple[str, ...]:
    """
    :param repository: The repository the session works in.
    :param document: The section it edits.
    :param text: What the section is to hold.
    :return: The command that edits the local instructions so.
    """
    local_instructions = document.local_instructions(repository)
    before = local_instructions.read()
    document.edit(repository, text)
    edited = TextFile(path=repository.project_root.parent / "edited-later.md")
    edited.write(text=local_instructions.read())
    local_instructions.write(text=before)
    return ("cp", edited.path.as_posix(), local_instructions.path.as_posix())


@later_text
@either_section
def test_an_edit_during_a_save_is_what_the_next_one_saves(
    edited_repository: ScratchRepository, document: SavedSection, later: str
):
    """
    The first save is this session's own, whatever was edited while it pushed.
    """
    saving = save_while(
        edited_repository,
        document,
        commands=(writing_of(edited_repository, document, later),),
    )
    saving_again = document.save(edited_repository)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert document.saved(edited_repository) == later
    assert document.text(edited_repository) == later


@later_text
@either_section
def test_an_edit_before_another_sessions_change_is_merged_is_kept_beside_it(
    edited_repository: ScratchRepository, document: SavedSection, later: str
):
    """
    The merge is saved and not shown, since the text was edited meanwhile; the next save
    joins the two.
    """
    writer = commit_of_another_writer(
        edited_repository,
        saved_path=document.saved_path,
        content="- Theirs.\n" + MIDDLE + LAST,
    )

    saving = save_while(
        edited_repository,
        document,
        commands=(
            push_of(writer),
            writing_of(edited_repository, document, later),
        ),
    )
    left = document.text(edited_repository)
    saving_again = document.save(edited_repository)

    both = later.replace(FIRST, "- Theirs.\n")
    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert left == later
    assert "session start" not in saving.stdout + saving.stderr
    assert document.saved(edited_repository) == both
    assert document.text(edited_repository) == both


@either_section
def test_an_edit_of_the_merged_text_is_what_the_next_save_saves(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    The merge was shown to the session, which then took its own change back while the
    save pushed again.
    """
    writer = commit_of_another_writer(
        edited_repository,
        saved_path=document.saved_path,
        content="- Theirs.\n" + MIDDLE + LAST,
    )
    later = "- Theirs.\n" + MIDDLE + LAST
    edit = alias_running((writing_of(edited_repository, document, later),))
    hook = edited_repository.project_root / ".git" / "hooks" / GitHook.PRE_PUSH

    saving = save_while(
        edited_repository,
        document,
        commands=(
            push_of(writer),
            ("git", "config", "alias.meanwhile", edit),
            ("rm", f"{hook.as_posix()}.has-run"),
        ),
    )
    saved = document.saved(edited_repository)
    saving_again = document.save(edited_repository)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert saved == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert document.saved(edited_repository) == later


@either_section
def test_a_save_that_a_later_one_overtakes_takes_nothing_back(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    Both are saves of this session, and the later one holds what it wants: its first
    change taken back, and another made.
    """
    later = "- Ours instead.\n" + MIDDLE + LAST

    saving = save_while(
        edited_repository,
        document,
        commands=(
            writing_of(edited_repository, document, later),
            run_of(edited_repository, document.saving_script),
        ),
    )

    assert saving.returncode == 0, saving.stderr
    assert document.saved(edited_repository) == later
    assert document.text(edited_repository) == later


def test_a_checkout_alone_leaves_the_progress_the_sessions_own(
    edited_repository: ScratchRepository,
):
    """
    Back on the branch, the text is still the one that was saved.
    """
    saving = save_while(
        edited_repository,
        PROGRESS,
        commands=(("git", "checkout", "--quiet", OTHER_BRANCH),),
    )
    edited_repository.run_git("checkout", "--quiet", ScratchBranch.WORK)
    PROGRESS.edit(edited_repository, UNDONE)
    saving_again = PROGRESS.save(edited_repository)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert PROGRESS.saved(edited_repository) == UNDONE


@later_text
def test_a_file_edited_during_a_save_is_what_the_next_one_saves(
    edited_repository: ScratchRepository, tmp_path: Path, later: str
):
    """
    Progress saved from a file is the session's own too.
    """
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text=FIRST + MIDDLE + "- Ours.\n")
    edited = TextFile(path=tmp_path / "edited-later.md")
    edited.write(text=later)
    arguments = ("--source", source.path.as_posix())

    saving = save_while(
        edited_repository,
        PROGRESS,
        *arguments,
        commands=(("cp", edited.path.as_posix(), source.path.as_posix()),),
    )
    saving_again = PROGRESS.save(edited_repository, *arguments)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert PROGRESS.saved(edited_repository) == later


@later_text
def test_a_session_start_replaces_no_progress_saved_from_a_file(
    edited_repository: ScratchRepository, tmp_path: Path, later: str
):
    """
    What the session start read is not what the file was made from, so the next save
    keeps what the other session changed too.
    """
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text=FIRST + MIDDLE + "- Ours.\n")
    edited = TextFile(path=tmp_path / "edited-later.md")
    edited.write(text=later)
    arguments = ("--source", source.path.as_posix())
    writer = commit_of_another_writer(
        edited_repository,
        saved_path=PROGRESS.saved_path,
        content="- Theirs.\n" + MIDDLE + LAST,
    )

    saving = save_while(
        edited_repository,
        PROGRESS,
        *arguments,
        commands=(
            push_of(writer),
            run_of(edited_repository),
            ("cp", edited.path.as_posix(), source.path.as_posix()),
        ),
    )
    saved = PROGRESS.saved(edited_repository)
    saving_again = PROGRESS.save(edited_repository, *arguments)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert saved == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    assert PROGRESS.saved(edited_repository) == later.replace(FIRST, "- Theirs.\n")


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


def test_a_file_without_a_section_is_saved_where_the_branch_holds_its_notes_already(
    two_session_repository: ScratchRepository,
):
    """
    A push may land although its answer is lost: the save is then complete, and the next
    one replaces nothing the session never read.
    """
    local_instructions = NOTES.local_instructions(two_session_repository)
    local_instructions.write(text="- A quick note.\n")

    saving = run_while_another_writer_saves(
        two_session_repository,
        script_name=NOTES.saving_script,
        saved_path=NOTES.saved_path,
        content="- A quick note.\n",
    )
    (two_session_repository.project_root / ".git" / "hooks" / GitHook.PRE_PUSH).unlink()
    local_instructions.write(text="- A longer note.\n")
    saving_again = NOTES.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert saving_again.returncode == 0, saving_again.stderr
    assert NOTES.saved(two_session_repository) == "- A longer note.\n"


# %% a text another session removes meanwhile


@either_section
def test_a_save_says_that_it_puts_back_what_another_session_removed(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    The other session may have removed the file on purpose.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, "- Ours.\n")

    saving = run_while_another_writer_saves(
        two_session_repository,
        script_name=document.saving_script,
        saved_path=document.saved_path,
        content=None,
    )

    assert saving.returncode == 0, saving.stderr
    assert document.saved(two_session_repository) == "- Ours.\n"
    assert f"removed '{document.saved_path.as_posix()}'" in saving.stderr


@either_section
def test_a_save_that_puts_nothing_back_does_not_say_so(
    edited_repository: ScratchRepository, document: SavedSection
):
    """
    Every push after the removal is refused.
    """
    writer = commit_of_another_writer(
        edited_repository, saved_path=document.saved_path, content=None
    )
    remote = edited_repository.notes_remote_path
    refuse_first_pushes(edited_repository, refusals=0)

    stopped = save_while(
        edited_repository,
        document,
        commands=(
            push_of(writer),
            ("git", "-C", remote.as_posix(), "config", "refusal.remaining", "99"),
        ),
    )

    assert stopped.returncode == 1
    assert "removed" not in stopped.stderr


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
