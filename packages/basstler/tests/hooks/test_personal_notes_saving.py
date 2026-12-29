"""
Integration tests for save-personal-notes.sh: what it takes from the project's local
instructions as the personal notes, and pushes to the personal-notes branch.

Runs the real scripts against a local `git init --bare` fixture instead of a real
remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import FileSuffix, PluginLocation, ProjectLocation
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository

# %% the scratch layout


@pytest.fixture
def notes_saving_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the real session-start.sh, save-personal-notes.sh and
    the files they read, with a notes branch published to its notes remote that holds no
    personal notes yet.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to run session-start.sh and then save notes.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file()}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


# %% two sessions of one clone


def test_notes_are_saved_while_another_save_is_pushing(
    notes_saving_repository: ScratchRepository,
):
    """
    A save that has not finished, or was cut off before it could clean up, does not stop
    the next one.
    """
    notes = "- Open every pull request as a draft.\n"
    notes_saving_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS, content=notes
    )

    notes_saving_repository.run_save_twice_at_once(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert (
        notes_saving_repository.published_file(
            path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
        )
        == notes
    )


# %% first notes written beside what the session start generated


def test_first_notes_are_saved_without_the_sections_the_session_start_generated(
    notes_saving_repository: ScratchRepository, tmp_path: Path
):
    """
    Notes written above the generated sections, before any were saved, are saved alone:

    the session rules and the pull request progress stay out of them.
    """
    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert session_start.returncode == 0, session_start.stderr
    local_instructions = (
        notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    first_notes = "- Open every pull request as a draft.\n"
    local_instructions.write_text(
        first_notes + local_instructions.read_text(encoding="utf-8"), encoding="utf-8"
    )

    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert saving.returncode == 0, saving.stderr
    checkout = notes_saving_repository.clone_notes_branch(
        destination=tmp_path / "notes"
    )
    saved_notes = (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
        encoding="utf-8"
    )
    assert saved_notes == first_notes


# %% notes on the branch the session never read


@pytest.mark.parametrize("written", ["", "- Written before the notes were read.\n"])
def test_notes_the_session_never_read_are_not_replaced(
    notes_saving_repository: ScratchRepository, written: str
):
    """
    Local instructions without a notes section, as a session start that could not reach
    the notes leaves them, never replace the notes the branch holds.
    """
    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert session_start.returncode == 0, session_start.stderr
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    local_instructions.write(text=written + local_instructions.read())
    unread_notes = "- Notes of many sessions.\n"
    notes_saving_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content=unread_notes
    )

    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert saving.returncode != 0
    assert (
        notes_saving_repository.published_file(
            path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
        )
        == unread_notes
    )


def test_first_notes_are_saved_again_in_the_same_session(
    notes_saving_repository: ScratchRepository,
):
    """
    The notes a save put on the branch are the session's own, which it may replace
    before the next session start writes their section; the empty file a new notes
    branch starts with holds none.
    """
    notes_saving_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content=""
    )
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    latest_notes = "- Open every pull request as a draft, on a branch.\n"
    for notes in ("- Open every pull request as a draft.\n", latest_notes):
        local_instructions.write(text=notes)
        saving = notes_saving_repository.run_hook_script(
            script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
        )
        assert saving.returncode == 0, saving.stderr

    assert (
        notes_saving_repository.published_file(
            path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
        )
        == latest_notes
    )


# %% a notes remote whose URL holds a credential


def test_neither_script_shows_the_credential_of_the_notes_remote(
    notes_saving_repository: ScratchRepository,
):
    """
    A notes remote set as a URL is shown without the token it holds: in what the session
    start prints and writes, and in what the save prints.
    """
    token = "a-token-of-no-known-shape"
    address = "notes.example/owner/notes"
    url = f"https://user:{token}@{address}"
    notes_saving_repository.run_git(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.REPLACED_ADDRESS.key(
            name=notes_saving_repository.notes_remote_path.as_posix()
        ),
        url,
    )
    notes_saving_repository.run_git(
        GitSubcommand.CONFIGURATION, PersonalNotesSetting.REMOTE.git_config_key, url
    )
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )

    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    generated = local_instructions.read()
    local_instructions.write(text="- Open every pull request as a draft.\n" + generated)
    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert (session_start.returncode, saving.returncode) == (0, 0), saving.stderr
    assert address in generated
    assert address in saving.stdout
    for shown in (
        session_start.stdout,
        session_start.stderr,
        generated,
        saving.stdout,
        saving.stderr,
    ):
        assert token not in shown


# %% notes whose last line does not end


def test_notes_whose_last_line_does_not_end_are_saved_alone(
    notes_saving_repository: ScratchRepository,
):
    """
    Notes edited without a final line break, as on GitHub, are saved back without the
    sections that follow them.
    """
    notes_saving_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- Last."
    )
    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert session_start.returncode == 0, session_start.stderr
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    local_instructions.write(
        text=local_instructions.read().replace("- Last.", "- Added.\n- Last.")
    )

    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert saving.returncode == 0, saving.stderr
    assert (
        notes_saving_repository.published_file(
            path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
        )
        == "- Added.\n- Last.\n"
    )


def test_progress_whose_last_line_does_not_end_keeps_its_section_apart(
    notes_saving_repository: ScratchRepository,
):
    """
    The marker ending the section stands on a line of its own, where a save looks for
    it.
    """
    progress = "- Next: write the tests."
    notes_saving_repository.update_notes_branch_file(
        relative_path=PersonalNotesPath.PULL_REQUEST_PROGRESS
        / f"{ScratchBranch.WORK}{FileSuffix.MARKDOWN}",
        content=progress,
    )

    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )

    assert session_start.returncode == 0, session_start.stderr
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    ).read()
    assert (
        ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=f"{progress}\n")
        in local_instructions
    )


# %% the project's commit hooks


def test_the_projects_commit_hooks_do_not_stop_the_save(
    notes_saving_repository: ScratchRepository, tmp_path: Path
):
    """
    The project's pre-commit checks do not run on the notes branch, which carries none
    of the files they check.
    """
    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert session_start.returncode == 0, session_start.stderr
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    notes = "- Open every pull request as a draft.\n"
    local_instructions.write(text=notes + local_instructions.read())
    notes_saving_repository.reject_every_commit()

    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert saving.returncode == 0, saving.stderr
    checkout = notes_saving_repository.clone_notes_branch(
        destination=tmp_path / "notes"
    )
    assert (
        TextFile(path=checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read()
        == notes
    )


# %% another session of the clone


def test_notes_are_saved_while_another_session_fetches_them(
    notes_saving_repository: ScratchRepository,
):
    """
    A save whose fetch another session of the clone overtakes still finds the branch.
    """
    session_start = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert session_start.returncode == 0, session_start.stderr
    local_instructions = TextFile(
        path=notes_saving_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    notes = "- Open every pull request as a draft.\n"
    local_instructions.write(text=notes + local_instructions.read())
    notes_saving_repository.fetch_notes_elsewhere_during_the_next_fetch(
        new_notes=ProjectLocation.PERSONAL_NOTES / "another-file.md"
    )

    saving = notes_saving_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )

    assert saving.returncode == 0, saving.stderr
    assert (
        notes_saving_repository.published_file(
            path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
        )
        == notes
    )
