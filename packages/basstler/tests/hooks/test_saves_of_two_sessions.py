"""
Integration tests for saving what two sessions both changed: save-personal-notes.sh and
save-pr-progress.sh, run after the real session-start.sh against a local bare repository
standing in for the notes remote.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.bash import Bash, LocatedProgram
from basstler.git_vocabulary.configuration import (
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import (
    FileSuffix,
    PluginLocation,
    ProjectLocation,
    WorktreeStateLocation,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository

from .test_refused_pushes import run_while, run_while_another_writer_saves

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
            GitSubcommand.SHOW,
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


@either_section
def test_a_save_another_session_gets_ahead_of_is_left_to_save_again(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    Where another session pushes during the save, it says so and neither saves nor
    changes anything, and the next save keeps the changes of both.
    """
    document.save_from_another_session(two_session_repository, FIRST + MIDDLE + LAST)
    document.start_session(two_session_repository)
    ours = FIRST + MIDDLE + "- Ours.\n"
    theirs = "- Theirs.\n" + MIDDLE + LAST
    document.edit(two_session_repository, ours)

    stopped = run_while_another_writer_saves(
        two_session_repository,
        script_name=document.saving_script,
        saved_path=document.saved_path,
        content=theirs,
    )
    left = (
        document.text(two_session_repository),
        document.saved(two_session_repository),
    )
    saving = document.save(two_session_repository)

    assert stopped.returncode == 1
    assert "Save again to merge the two." in stopped.stderr
    assert left == (ours, theirs)
    assert saving.returncode == 0, saving.stderr
    assert (
        document.saved(two_session_repository) == "- Theirs.\n" + MIDDLE + "- Ours.\n"
    )


# %% a session start during a save


def save_while_a_session_starts(
    repository: ScratchRepository,
    document: SavedSection,
    *arguments: str,
    after: str = "true",
) -> subprocess.CompletedProcess[str]:
    """
    :param repository: The repository the session works in.
    :param document: What it saves.
    :param arguments: The arguments of the saving script.
    :param after: A shell command that runs just before the other session starts.
    :return: The finished save, which another session start in this clone ran during.
    """
    script = repository.plugin_root.joinpath(
        PluginLocation.HOOKS.value.name, PluginLocation.SESSION_START_SCRIPT.name
    )
    command = Bash.locate(environment=os.environ).command(script.as_posix())
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.ALIAS.key(name="start-a-session"),
        f"!{after} && {shlex.join(command)}",
    )
    return run_while(
        repository,
        *arguments,
        script_name=document.saving_script,
        worktree=repository.project_root,
        command="start-a-session",
    )


@either_section
def test_a_session_start_during_a_save_does_not_undo_it(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    The session start puts back the text from before the save, which the next save does
    not take for this session's change.
    """
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, FIRST + "- Ours.\n")

    saving = save_while_a_session_starts(two_session_repository, document)
    put_back = document.text(two_session_repository)
    saving_again = document.save(two_session_repository)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert put_back == FIRST
    assert document.saved(two_session_repository) == FIRST + "- Ours.\n"


@either_section
def test_edits_a_session_start_replaced_are_added_to_what_another_session_saved(
    two_session_repository: ScratchRepository, document: SavedSection
):
    """
    The stopped save says where the edits are.

    The lines added from there are saved beside those the session start read.
    """
    remote = two_session_repository.notes_remote_path
    branch = f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
    document.save_from_another_session(two_session_repository, FIRST)
    document.start_session(two_session_repository)
    document.edit(two_session_repository, FIRST + "- Ours.\n")
    read = two_session_repository.run_git(
        GitSubcommand.REVISION_PARSE, branch, cwd=remote
    ).stdout
    document.save_from_another_session(two_session_repository, "- Theirs.\n" + FIRST)
    theirs = two_session_repository.run_git(
        GitSubcommand.REVISION_PARSE, branch, cwd=remote
    ).stdout
    two_session_repository.run_git(
        GitSubcommand.UPDATE_REFERENCE, branch, read.strip(), cwd=remote
    )
    copies = (
        two_session_repository.project_root
        / ".git"
        / WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
    )

    stopped = save_while_a_session_starts(
        two_session_repository,
        document,
        after=shlex.join(
            [
                LocatedProgram.GIT,
                f"--git-dir={remote.as_posix()}",
                GitSubcommand.UPDATE_REFERENCE,
                branch,
                theirs.strip(),
            ]
        ),
    )
    (copy,) = copies.iterdir()
    shown = document.text(two_session_repository)
    edited = document.section.within(text=TextFile(path=copy).read())
    lacking = [line for line in edited.splitlines(True) if line not in shown]
    document.edit(two_session_repository, shown + "".join(lacking))
    saving = document.save(two_session_repository)

    assert (stopped.returncode, saving.returncode) == (1, 0), saving.stderr
    assert f"'{copies.as_posix()}'" in stopped.stderr
    assert document.saved(two_session_repository) == (
        "- Theirs.\n" + FIRST + "- Ours.\n"
    )


def test_a_session_start_during_a_save_from_a_file_leaves_the_file_the_sessions_own(
    two_session_repository: ScratchRepository, tmp_path: Path
):
    """
    No session start writes that file, so a line taken out of it again is taken out of
    the saved progress.
    """
    PROGRESS.save_from_another_session(two_session_repository, FIRST)
    PROGRESS.start_session(two_session_repository)
    source = TextFile(path=tmp_path / "progress.md")
    source.write(text=FIRST + "- Ours.\n")
    arguments = ("--source", source.path.as_posix())

    saving = save_while_a_session_starts(two_session_repository, PROGRESS, *arguments)
    source.write(text=FIRST)
    saving_again = PROGRESS.save(two_session_repository, *arguments)

    assert (saving.returncode, saving_again.returncode) == (0, 0), saving_again.stderr
    assert PROGRESS.saved(two_session_repository) == FIRST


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
        two_session_repository.run_git(
            GitSubcommand.CONFIGURATION, GitConfigurationKey.MERGE_CONFLICT_STYLE, style
        )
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
        GitSubcommand.REVISION_PARSE,
        f"{ScratchBranch.PERSONAL_NOTES}:{NOTES.saved_path.as_posix()}",
        cwd=two_session_repository.notes_remote_path,
    )
    expected_blob = two_session_repository.run_git(GitSubcommand.HASH_OBJECT, str(both))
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


# %% another branch checked out during a session

NEXT_BRANCH = "next-work-branch"
"""
The branch checked out after the one the session started on.
"""

NEXT_PROGRESS = replace(
    PROGRESS,
    saved_path=PersonalNotesPath.PULL_REQUEST_PROGRESS
    / f"{NEXT_BRANCH}{FileSuffix.MARKDOWN}",
)
"""
The progress of that branch.
"""


def test_a_session_start_after_changing_branch_loads_that_branch_s_progress(
    two_session_repository: ScratchRepository,
):
    """
    What was saved for the branch checked out takes the place of the section of the
    branch before, whose saved progress stays as it was.
    """
    NEXT_PROGRESS.save_from_another_session(two_session_repository, MIDDLE)
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    before = PROGRESS.save(two_session_repository)
    two_session_repository.run_git(GitSubcommand.SWITCH, GitOption.CREATE, NEXT_BRANCH)

    NEXT_PROGRESS.start_session(two_session_repository)
    loaded = NEXT_PROGRESS.text(two_session_repository)
    NEXT_PROGRESS.edit(two_session_repository, loaded + LAST)
    after = NEXT_PROGRESS.save(two_session_repository)

    assert (before.returncode, after.returncode) == (0, 0), after.stderr
    assert loaded == MIDDLE
    assert PROGRESS.saved(two_session_repository) == FIRST
    assert NEXT_PROGRESS.saved(two_session_repository) == MIDDLE + LAST


@pytest.mark.parametrize(
    ("checked_out", "arguments"),
    [
        pytest.param(NEXT_BRANCH, (), id="checked out"),
        pytest.param(ScratchBranch.WORK, ("--branch", NEXT_BRANCH), id="named"),
    ],
)
def test_the_progress_section_of_one_branch_is_never_saved_for_another(
    two_session_repository: ScratchRepository,
    checked_out: str,
    arguments: tuple[str, ...],
):
    """
    The save stops, naming both branches, and the text stays in the section.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    two_session_repository.run_git(GitSubcommand.BRANCH, NEXT_BRANCH)
    two_session_repository.run_git(GitSubcommand.SWITCH, checked_out)

    stopped = PROGRESS.save(two_session_repository, *arguments)

    assert stopped.returncode == 1
    assert f"'{NEXT_BRANCH}'" in stopped.stderr
    assert f"'{ScratchBranch.WORK}'" in stopped.stderr
    assert PROGRESS.text(two_session_repository) == FIRST
    assert two_session_repository.published_file(path=NEXT_PROGRESS.saved_path) is None


def test_a_blank_line_below_the_comment_still_leaves_the_section_its_branch_s(
    two_session_repository: ScratchRepository,
):
    """
    A formatter may put blank space between the comment and the section.
    """
    PROGRESS.start_session(two_session_repository)
    local_instructions = PROGRESS.local_instructions(two_session_repository)
    section = PROGRESS.section.around(content=PROGRESS.text(two_session_repository))
    local_instructions.write(
        text=local_instructions.read().replace(f"-->\n{section}", f"--> \n\n{section}")
    )
    two_session_repository.run_git(GitSubcommand.SWITCH, GitOption.CREATE, NEXT_BRANCH)

    stopped = PROGRESS.save(two_session_repository)

    assert stopped.returncode == 1
    assert two_session_repository.published_file(path=NEXT_PROGRESS.saved_path) is None


def test_the_progress_section_is_saved_for_its_own_branch_from_another(
    two_session_repository: ScratchRepository,
):
    """
    The refusal offers it, so that no other branch has to be checked out.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    two_session_repository.run_git(GitSubcommand.SWITCH, GitOption.CREATE, NEXT_BRANCH)

    stopped = PROGRESS.save(two_session_repository)
    offered = ("--branch", ScratchBranch.WORK)
    saving = PROGRESS.save(two_session_repository, *offered)

    assert shlex.join(offered) in stopped.stderr
    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(two_session_repository) == FIRST


@pytest.mark.parametrize(
    "comment_ending",
    ["'", "',", "', from another place than the notes"],
)
def test_a_comment_changed_after_the_branch_name_still_names_that_branch(
    two_session_repository: ScratchRepository, comment_ending: str
):
    """
    Only the branch the comment names decides what the section is saved for.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    local_instructions = PROGRESS.local_instructions(two_session_repository)
    named = f"PR progress for branch '{ScratchBranch.WORK}"
    before, _, after = local_instructions.read().partition(named)
    _, _, rest = after.partition("\n")
    local_instructions.write(text=f"{before}{named}{comment_ending}\n{rest}")

    saving = PROGRESS.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(two_session_repository) == FIRST


@pytest.mark.parametrize("tagged_first", [True, False])
def test_a_tag_named_like_the_branch_does_not_stop_the_save(
    two_session_repository: ScratchRepository, tagged_first: bool
):
    """
    While a tag has the branch's name git calls the branch ``heads/<name>``, which is
    the same branch.
    """
    tag = (GitSubcommand.TAG, ScratchBranch.WORK)
    if tagged_first:
        two_session_repository.run_git(*tag)
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    if not tagged_first:
        two_session_repository.run_git(*tag)

    saving = PROGRESS.save(two_session_repository)
    named = PROGRESS.save(two_session_repository, "--branch", ScratchBranch.WORK)

    assert (saving.returncode, named.returncode) == (0, 0), saving.stderr + named.stderr


@pytest.mark.parametrize("arguments", [(), ("--branch", SymbolicReference.HEAD)])
def test_without_a_branch_checked_out_the_save_offers_the_section_s_own(
    two_session_repository: ScratchRepository, arguments: tuple[str, ...]
):
    """
    During a rebase the refusal gives the option that saves without a checkout, which
    would undo the rebase.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    two_session_repository.run_git(GitSubcommand.SWITCH, GitOption.DETACH)

    stopped = PROGRESS.save(two_session_repository, *arguments)
    offered = ("--branch", ScratchBranch.WORK)
    saving = PROGRESS.save(two_session_repository, *offered)

    assert stopped.returncode == 1
    assert shlex.join(offered) in stopped.stderr
    assert saving.returncode == 0, saving.stderr
    assert PROGRESS.saved(two_session_repository) == FIRST


def test_on_the_default_branch_the_save_offers_no_other_branch(
    two_session_repository: ScratchRepository,
):
    """
    The section there is seldom the one of the branch a person would name.
    """
    PROGRESS.start_session(two_session_repository)
    two_session_repository.run_git(
        GitSubcommand.SWITCH, GitOption.FORCE_CREATE, ScratchBranch.INITIAL
    )

    stopped = PROGRESS.save(two_session_repository)

    assert stopped.returncode == 1
    assert "is checked out" in stopped.stderr
    assert "--branch" not in stopped.stderr


def test_the_progress_of_a_renamed_branch_is_saved_under_its_new_name(
    two_session_repository: ScratchRepository,
):
    """
    The section still names the branch as it was called at the session start.
    """
    PROGRESS.start_session(two_session_repository)
    PROGRESS.edit(two_session_repository, FIRST)
    two_session_repository.run_git(GitSubcommand.BRANCH, GitOption.MOVE, NEXT_BRANCH)

    saving = PROGRESS.save(two_session_repository)

    assert saving.returncode == 0, saving.stderr
    assert NEXT_PROGRESS.saved(two_session_repository) == FIRST


def test_a_new_branch_given_the_old_name_keeps_its_section_its_own(
    two_session_repository: ScratchRepository,
):
    """
    The section may be the new branch's, so it is not saved for the renamed one.
    """
    two_session_repository.run_git(GitSubcommand.BRANCH, GitOption.MOVE, NEXT_BRANCH)
    two_session_repository.run_git(
        GitSubcommand.SWITCH, GitOption.CREATE, ScratchBranch.WORK
    )
    PROGRESS.start_session(two_session_repository)
    two_session_repository.run_git(GitSubcommand.SWITCH, NEXT_BRANCH)

    stopped = PROGRESS.save(two_session_repository)

    assert stopped.returncode == 1
    assert two_session_repository.published_file(path=NEXT_PROGRESS.saved_path) is None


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
    two_session_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.AUTOMATIC_LINE_ENDINGS,
        converted_by_git,
    )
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
