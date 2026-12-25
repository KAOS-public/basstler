"""
Integration tests for what session-start.sh does with a CLAUDE.local.md that may hold
edits nobody saved, before it writes the file anew.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

import basstler.playbook.session_start
from basstler.locations import PluginLocation, ProjectLocation, WorktreeStateLocation
from basstler.playbook.hook_event import HookEvent
from basstler.text_file import TextFile
from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    PersonalNotesPath,
    PlaybookSnippet,
    RepositoryLocation,
)
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.plan_dataset import LandedItemsPlan
from basstler_testing.plugin_hooks import registered_hook_groups
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository

EDIT = "- written here and nowhere else\n"
"""
A line nobody saved.
"""

KEPT_COPIES = 20
"""
How many copies session-start.sh keeps.
"""

# %% the scratch layout


@pytest.fixture
def session_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository on a branch a plan tracks, with personal notes, whose
        session-start.sh has not run yet.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.install_package_environment()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    plan = LandedItemsPlan.read().manifest
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n",
            ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file(),
            PersonalNotesPath.BRANCH_INDEX: f"{ScratchBranch.WORK}\t{plan.identifier}\n",
            ProjectLocation.PLANS / plan.identifier / "plan.yaml": TextFile(
                path=DatasetLocation.PLAN_WITH_LANDED_ITEMS
            ).read(),
        }
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def start_session(repository: ScratchRepository, **environment: str) -> str:
    """
    :param environment: Variables to set for this start.
    :return: What session-start.sh prints.
    """
    result = repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name, **environment
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def local_instructions(repository: ScratchRepository) -> Path:
    """
    :return: The project's CLAUDE.local.md.
    """
    return repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS


def state_path(repository: ScratchRepository, location: WorktreeStateLocation) -> Path:
    """
    :param location: What session-start.sh keeps in the project's git directory.
    :return: Where that is, as git names it.
    """
    git_directory = repository.run_git("rev-parse", "--absolute-git-dir").stdout.strip()
    return Path(git_directory) / location


def kept_copies(repository: ScratchRepository) -> list[Path]:
    """
    :return: The copies session-start.sh kept, oldest first.
    """
    return sorted(
        state_path(repository, WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS).glob(
            "*"
        )
    )


def written_into(section: ClaudeLocalSection) -> Callable[[str], str]:
    """
    :param section: A section of CLAUDE.local.md.
    :return: The edit writing :data:`EDIT` as that section's last line.
    """
    closing = section.comment(text=f"END-{section}")
    return lambda text: text.replace(closing, f"{EDIT}{closing}")


# %% edits that may not be saved


@pytest.mark.parametrize(
    "edit",
    [
        pytest.param(written_into(ClaudeLocalSection.PERSONAL_NOTES), id="notes"),
        pytest.param(
            written_into(ClaudeLocalSection.PULL_REQUEST_PROGRESS), id="progress"
        ),
        pytest.param(written_into(ClaudeLocalSection.PLAN_ITEM), id="plan item"),
        pytest.param(lambda text: EDIT + text, id="outside the sections"),
        pytest.param(
            lambda text: written_into(ClaudeLocalSection.PERSONAL_NOTES)(text).replace(
                "\n", "\r\n"
            ),
            id="with other line endings",
        ),
    ],
)
def test_a_copy_of_an_edited_file_is_kept_and_named(
    session_repository: ScratchRepository, edit: Callable[[str], str]
):
    """
    The copy is the edited file, byte for byte.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    written = path.read_bytes().decode()
    edited = edit(written).encode()
    path.write_bytes(edited)

    output = start_session(session_repository)

    (copy,) = kept_copies(session_repository)
    assert EDIT.strip() not in written
    assert EDIT.strip() in edited.decode()
    assert copy.read_bytes() == edited
    assert path.read_bytes().decode() == written
    assert summary_value(output, SummaryLine.UNSAVED_EDITS) == summary_message(
        SummaryMessage.LOCAL_INSTRUCTIONS_COPIED, copy
    )


def test_a_copy_is_kept_also_where_the_shell_writes_the_file(
    session_repository: ScratchRepository,
):
    """
    It does so where the session-start steps cannot run, as they write it otherwise.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
    edited = path.read_bytes()
    session_repository.replace_package_module(
        module=basstler.playbook.session_start,
        stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB,
    )

    output = start_session(session_repository)

    (copy,) = kept_copies(session_repository)
    assert copy.read_bytes() == edited
    assert "- a rule\n" == ClaudeLocalSection.PERSONAL_NOTES.within(
        text=TextFile(path=path).read()
    )
    assert summary_value(output, SummaryLine.UNSAVED_EDITS) == summary_message(
        SummaryMessage.LOCAL_INSTRUCTIONS_COPIED, copy
    )


@pytest.mark.parametrize(
    "playbook", [PlaybookSnippet.SESSION_NOTES_FAILING, PlaybookSnippet.EMPTY]
)
def test_the_notes_are_loaded_where_no_step_loads_them(
    session_repository: ScratchRepository, playbook: Path
):
    """
    The step may fail, or the package an install that failed left in place be older than
    it.

    The file then holds what the step gives it, but for the header above the notes.
    """
    shutil.copytree(playbook, session_repository.project_root, dirs_exist_ok=True)

    output = start_session(session_repository)

    written = TextFile(path=local_instructions(session_repository)).read()
    assert ClaudeLocalSection.PERSONAL_NOTES.within(text=written) == "- a rule\n"
    assert (
        ClaudeLocalSection.SESSION_RULES.within(text=written)
        == TextFile(
            path=RepositoryLocation.HOOKS / PluginLocation.SESSION_RULES.name
        ).read()
    )
    assert summary_value(output, SummaryLine.PERSONAL_NOTES).startswith("loaded from")


def test_a_file_no_session_start_wrote_is_copied(session_repository: ScratchRepository):
    """
    Notes written by hand before the first session start are nowhere else.
    """
    TextFile(path=local_instructions(session_repository)).write(text=EDIT)

    start_session(session_repository)

    (copy,) = kept_copies(session_repository)
    assert TextFile(path=copy).read() == EDIT


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_a_file_that_is_no_utf_8_is_copied(
    session_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    An editor may write another encoding, which macOS's text tools stop at.
    """
    stub_bin.install(executable_name="tr", stub_name="text_tool_of_macos")
    edited = "- un café\n".encode("latin-1")
    local_instructions(session_repository).write_bytes(edited)

    start_session(
        session_repository,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path()
        },
    )

    (copy,) = kept_copies(session_repository)
    assert copy.read_bytes() == edited


def test_the_copy_of_a_linked_worktree_is_its_own(
    session_repository: ScratchRepository,
):
    """
    Each worktree has its own CLAUDE.local.md, so an edit in one says nothing about
    another.
    """
    start_session(session_repository)
    worktree = session_repository.project_root.parent / "worktree"
    session_repository.run_git("worktree", "add", "--quiet", str(worktree))
    linked = replace(session_repository, project_root=worktree)
    TextFile(path=local_instructions(linked)).write(text=EDIT)

    start_session(linked)
    start_session(session_repository)

    (copy,) = kept_copies(linked)
    assert TextFile(path=copy).read() == EDIT
    assert kept_copies(session_repository) == []


def test_the_session_start_after_a_compaction_keeps_a_copy(
    session_repository: ScratchRepository,
):
    """
    Claude Code runs the hook for a compaction too, in the middle of the work.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
    runner = session_repository.hook_runner(
        script_path=session_repository.plugin_root / PluginLocation.SESSION_START_SCRIPT
    )

    result = subprocess.run(
        runner.command,
        cwd=runner.project_root,
        env=runner.environment(overrides=session_repository.layout_variables),
        input=TextFile(path=DatasetLocation.SESSION_START_AFTER_COMPACTION).read(),
        capture_output=True,
        encoding="utf-8",
    )

    (copy,) = kept_copies(session_repository)
    assert result.returncode == 0, result.stderr
    assert EDIT in TextFile(path=copy).read()
    assert {
        group.matcher for group in registered_hook_groups(HookEvent.SESSION_START)
    } == {None}


def test_a_file_that_cannot_be_copied_is_left_as_it_is(
    session_repository: ScratchRepository,
):
    """
    Loading the notes again is worth less than the edits.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    edited = EDIT + TextFile(path=path).read()
    TextFile(path=path).write(text=edited)
    in_the_way = state_path(
        session_repository, WorktreeStateLocation.UNSAVED_LOCAL_INSTRUCTIONS
    )
    TextFile(path=in_the_way).write(text="a file, not a directory\n")

    output = start_session(session_repository)

    assert TextFile(path=path).read() == edited
    line = summary_value(output, SummaryLine.UNSAVED_EDITS)
    copy = Path(line.split("'")[1])
    assert copy.parent == in_the_way
    assert line == summary_message(SummaryMessage.LOCAL_INSTRUCTIONS_NOT_REPLACED, copy)


# %% a start that cannot keep its records


def test_a_start_that_cannot_record_what_it_wrote_says_so(
    session_repository: ScratchRepository,
):
    """
    The notes are loaded all the same.
    """
    in_the_way = state_path(
        session_repository, WorktreeStateLocation.WRITTEN_LOCAL_INSTRUCTIONS_HASH
    )
    in_the_way.mkdir(parents=True)

    outputs = [start_session(session_repository), start_session(session_repository)]

    not_recorded = summary_message(
        SummaryMessage.LOCAL_INSTRUCTIONS_NOT_RECORDED, in_the_way
    )
    assert [summary_value(output, SummaryLine.UNSAVED_EDITS) for output in outputs] == [
        not_recorded
    ] * 2
    assert local_instructions(session_repository).is_file()
    assert kept_copies(session_repository) == []


def test_a_copy_is_named_also_where_the_start_cannot_record_what_it_wrote(
    session_repository: ScratchRepository,
):
    """
    The edits are copied once, since the file is replaced.
    """
    in_the_way = state_path(
        session_repository, WorktreeStateLocation.WRITTEN_LOCAL_INSTRUCTIONS_HASH
    )
    in_the_way.mkdir(parents=True)
    TextFile(path=local_instructions(session_repository)).write(text=EDIT)

    output = start_session(session_repository)
    start_session(session_repository)

    (copy,) = kept_copies(session_repository)
    lines = [line.strip() for line in output.splitlines()]
    named = lines.index(
        f"{SummaryLine.UNSAVED_EDITS}:   "
        + summary_message(SummaryMessage.LOCAL_INSTRUCTIONS_COPIED, copy)
    )
    assert lines[named + 1] == summary_message(
        SummaryMessage.LOCAL_INSTRUCTIONS_NOT_RECORDED, in_the_way
    )


def test_a_directory_in_place_of_the_file_does_not_stop_the_start(
    session_repository: ScratchRepository,
):
    """
    It holds no edits of the file, so nothing is copied.
    """
    local_instructions(session_repository).mkdir()

    start_session(session_repository)

    assert kept_copies(session_repository) == []


# %% nothing that could be lost


def test_no_copy_is_kept_where_nothing_was_edited(
    session_repository: ScratchRepository,
):
    """
    There is no old file at the first start, and the later ones find what the last
    wrote, also after the notes changed on their branch.
    """
    outputs = [start_session(session_repository), start_session(session_repository)]
    session_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- another\n"
    )
    outputs.append(start_session(session_repository))

    assert kept_copies(session_repository) == []
    assert not any(f"{SummaryLine.UNSAVED_EDITS}:" in output for output in outputs)


def test_no_copy_is_kept_of_other_line_endings_alone(
    session_repository: ScratchRepository,
):
    """
    An editor that ends every line another way changed no text.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    start_session(session_repository)

    assert kept_copies(session_repository) == []


def test_no_copy_is_kept_of_an_edit_that_was_saved(
    session_repository: ScratchRepository,
):
    """
    The next session start writes the saved edit into the file itself.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    edited = written_into(ClaudeLocalSection.PERSONAL_NOTES)(TextFile(path=path).read())
    TextFile(path=path).write(text=edited)
    saving = session_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    start_session(session_repository)

    assert saving.returncode == 0, saving.stderr
    assert TextFile(path=path).read() == edited
    assert kept_copies(session_repository) == []


# %% how many copies there are


def test_an_edit_is_copied_once_and_kept_by_the_starts_after(
    session_repository: ScratchRepository,
):
    """
    A second start in a row finds the file the first one wrote.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
    start_session(session_repository)
    copies = kept_copies(session_repository)

    start_session(session_repository)

    assert len(copies) == 1
    assert kept_copies(session_repository) == copies


def test_only_the_oldest_copies_are_dropped(session_repository: ScratchRepository):
    """
    The copy just made is never the one dropped.
    """
    start_session(session_repository)
    path = local_instructions(session_repository)
    TextFile(path=path).write(text=EDIT + TextFile(path=path).read())
    start_session(session_repository)
    (first,) = kept_copies(session_repository)
    older = [
        first.with_name(f"200001{day:02}T000000Z-0123456789ab.md")
        for day in range(1, KEPT_COPIES + 1)
    ]
    for copy in older:
        shutil.copy(first, copy)
    edited = EDIT * 2 + TextFile(path=path).read()
    TextFile(path=path).write(text=edited)

    start_session(session_repository)

    copies = kept_copies(session_repository)
    assert len(copies) == KEPT_COPIES
    assert not set(older[:2]) & set(copies)
    assert {first, *older[2:]} < set(copies)
    (latest,) = set(copies) - {first, *older}
    assert TextFile(path=latest).read() == edited
