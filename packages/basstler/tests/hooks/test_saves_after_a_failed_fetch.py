"""
Integration tests for saving a section of the local instructions in a session whose
start could not fetch the notes branch, so that the section may be older than what is
saved.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from subprocess import CompletedProcess

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.locations import FileSuffix, PluginLocation, ProjectLocation
from basstler.personal_notes.locations import PersonalNotesProjectLocation
from basstler.text_file import TextFile

from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import ScratchRepository

# %% the sessions


@dataclass(frozen=True, kw_only=True)
class SavedSection:
    """
    A section of the local instructions a script saves to the notes branch.
    """

    section: ClaudeLocalSection
    """
    The section.
    """

    script: PluginLocation
    """
    What saves it.
    """

    saved_path: PurePosixPath
    """
    Where the notes branch holds it.
    """


@dataclass(frozen=True, kw_only=True)
class SessionsOfOneClone:
    """
    The sessions that start in one clone and save one section, one after another.
    """

    repository: ScratchRepository
    """
    The clone, and the remote of its notes.
    """

    saved_section: SavedSection
    """
    The section they save.
    """

    @property
    def local_instructions(self) -> TextFile:
        """
        :return: The file holding the section.
        """
        return TextFile(
            path=self.repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
        )

    def start(self) -> None:
        """
        Start a session that reaches the notes' remote.
        """
        result = self.repository.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        assert result.returncode == 0, result.stderr

    def start_without_remote(self) -> None:
        """
        Start a session while the notes' remote cannot be reached.
        """
        self.repository.resolve_notes_remote_to(remote=Path("gone.git"))
        self.start()
        self.repository.resolve_notes_remote_to()

    def add_to_section(self, *, line: str) -> None:
        """
        :param line: What the session adds to the section, as its last line.
        """
        section = self.saved_section.section
        instructions = self.local_instructions.read()
        content = section.within(text=instructions)
        self.local_instructions.write(
            text=instructions.replace(
                section.around(content=content),
                section.around(content=f"{content}{line}"),
            )
        )

    def save(self) -> CompletedProcess[str]:
        """
        :return: The finished save of the section.
        """
        return self.repository.run_hook_script(
            script_name=self.saved_section.script.name
        )

    def saved_elsewhere(self, *, text: str) -> None:
        """
        :param text: What another clone saves as the section.
        """
        self.repository.update_notes_branch_file(
            relative_path=self.saved_section.saved_path, content=text
        )

    def saved_text(self) -> str | None:
        """
        :return: What the notes branch holds of the section.
        """
        return self.repository.published_file(path=self.saved_section.saved_path)


@pytest.fixture(
    params=[
        SavedSection(
            section=ClaudeLocalSection.PERSONAL_NOTES,
            script=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT,
            saved_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT,
        ),
        SavedSection(
            section=ClaudeLocalSection.PULL_REQUEST_PROGRESS,
            script=PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT,
            saved_path=PersonalNotesProjectLocation.PULL_REQUEST_PROGRESS
            / f"{ScratchBranch.WORK}{FileSuffix.MARKDOWN}",
        ),
    ],
    ids=lambda saved_section: saved_section.section,
)
def sessions(
    request: pytest.FixtureRequest, scratch_repository: ScratchRepository
) -> SessionsOfOneClone:
    """
    :return: The sessions of a clone whose first has read ``- a rule`` in the section.
    """
    sessions = SessionsOfOneClone(
        repository=scratch_repository, saved_section=request.param
    )
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        sessions.saved_section.script.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={sessions.saved_section.saved_path: "- a rule\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    sessions.start()
    # Installed last: the session start above needs no step of the package's.
    scratch_repository.install_package()
    return sessions


# %% saving


def test_text_saved_elsewhere_and_never_read_is_not_replaced(
    sessions: SessionsOfOneClone,
):
    """
    The save stops, with what the other clone saved left in place.
    """
    text_never_read = "- a rule\n- a colleague's rule\n"
    sessions.saved_elsewhere(text=text_never_read)
    sessions.start_without_remote()
    sessions.add_to_section(line="- my rule\n")

    save = sessions.save()

    assert save.returncode == 1
    assert sessions.saved_text() == text_never_read


def test_text_nobody_changed_since_it_was_read_is_saved_over(
    sessions: SessionsOfOneClone,
):
    """
    Also where the session before had left a line unsaved, and once more after the save.
    """
    sessions.start_without_remote()
    sessions.add_to_section(line="- my rule\n")
    sessions.start_without_remote()

    for line, expected in (
        ("- my second\n", "- a rule\n- my rule\n- my second\n"),
        ("- my third\n", "- a rule\n- my rule\n- my second\n- my third\n"),
    ):
        sessions.add_to_section(line=line)
        save = sessions.save()
        assert save.returncode == 0, save.stderr
        assert sessions.saved_text() == expected
        DirectoryTree(root=sessions.repository.project_root.parent / "verify").remove()


def test_text_read_by_a_later_session_start_is_saved_over(
    sessions: SessionsOfOneClone,
):
    """
    Starting again with the remote reachable is what makes the save go through.
    """
    sessions.saved_elsewhere(text="- a rule\n- a colleague's rule\n")
    sessions.start_without_remote()
    sessions.start()
    sessions.add_to_section(line="- my rule\n")

    save = sessions.save()

    assert save.returncode == 0, save.stderr
    assert sessions.saved_text() == "- a rule\n- a colleague's rule\n- my rule\n"
