"""
Tests for :mod:`basstler.personal_notes.session_start_steps`: the notes and the session
rules a session start writes into the project's local instructions.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.document_references import CitedNames, ShippedModules
from basstler.locations import BasstlerVariable, PluginLocation, ProjectLocation
from basstler.personal_notes.session_start_steps import (
    CitedNamesCheck,
    CitedNamesLine,
    PersonalNotesLine,
    PersonalNotesLoading,
    SessionRulesLoading,
)
from basstler.playbook.local_instructions import LocalInstructionsSection
from basstler.playbook.session_start import StepReport
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.notes import ClaudeLocalSection
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.scratch_repository import ScratchRepository

NOTES_REMOTE_NAME = "notes"
"""
The remote the clone reads its notes from.
"""


@pytest.fixture
def clone(notes_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A clone reading its notes from a remote of a fixed name.
    """
    notes_repository.add_remote(
        name=NOTES_REMOTE_NAME, url=str(notes_repository.notes_remote_path)
    )
    notes_repository.run_git(
        "config", PersonalNotesSetting.REMOTE.git_config_key, NOTES_REMOTE_NAME
    )
    return notes_repository


def give_notes(repository: ScratchRepository, *, text: str) -> None:
    """
    :param repository: The clone.
    :param text: What the notes on its notes branch are to hold.
    """
    repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content=text
    )


# %% the session rules


def test_the_session_rules_are_the_plugin_s_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    They are read from the plugin alone, so a clone without notes has them too.
    """
    monkeypatch.setenv(
        BasstlerVariable.PLUGIN_ROOT, RepositoryLocation.PLUGIN.as_posix()
    )
    report = SessionRulesLoading().run(project_root=tmp_path)

    assert report.line is None
    assert (
        ClaudeLocalSection.SESSION_RULES.within(text=report.local_instructions)
        == TextFile(
            path=RepositoryLocation.HOOKS / PluginLocation.SESSION_RULES.name
        ).read()
    )


def test_a_plugin_without_session_rules_has_no_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Nothing is said of it either.
    """
    monkeypatch.setenv(BasstlerVariable.PLUGIN_ROOT, tmp_path.as_posix())

    assert SessionRulesLoading().run(project_root=tmp_path) is None


# %% the notes


def test_the_notes_are_loaded_under_a_header_saying_where_they_are_from(
    clone: ScratchRepository,
):
    """
    The header also says how an edit of them is saved.
    """
    assert PersonalNotesLoading().run(project_root=clone.project_root) == StepReport(
        line=PersonalNotesLine.LOADED.format(
            branch=PersonalNotesSetting.BRANCH.default,
            notes_path=PersonalNotesSetting.PATH.default,
            serving_remote=NOTES_REMOTE_NAME,
        ),
        local_instructions=TextFile(
            path=DatasetLocation.LOCAL_INSTRUCTIONS_OF_THE_NOTES
        ).read(),
    )


@pytest.mark.parametrize(
    ("saved", "loaded"),
    [
        ("    an indented line\n\n\n", "    an indented line\n\n\n"),
        ("no line break at the end", "no line break at the end\n"),
        ("", ""),
    ],
    ids=["whitespace around them", "no final line break", "empty"],
)
def test_the_notes_are_loaded_as_they_were_saved(
    clone: ScratchRepository, saved: str, loaded: str
):
    """
    Saving them again without an edit changes at most their missing last line break.
    """
    give_notes(clone, text=saved)

    report = PersonalNotesLoading().run(project_root=clone.project_root)

    assert report.local_instructions.endswith(
        LocalInstructionsSection.PERSONAL_NOTES.around(content=loaded)
    )


def test_a_notes_branch_without_notes_has_no_section(clone: ScratchRepository):
    """
    The row says so.
    """
    clone.remove_from_notes_branch(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
    )

    assert PersonalNotesLoading().run(project_root=clone.project_root) == StepReport(
        line=PersonalNotesLine.NOT_FOUND
    )


# %% the names the notes cite


def test_notes_naming_only_shipped_modules_and_skills_are_reported_current(
    clone: ScratchRepository,
):
    """
    Nothing is listed.
    """
    assert CitedNamesCheck().run(project_root=clone.project_root) == StepReport(
        line=CitedNamesLine.CURRENT
    )


def test_every_name_the_notes_cite_that_is_no_longer_shipped_is_listed(
    clone: ScratchRepository,
):
    """
    Notes outlive the release they were written against, so a session is told up front
    which of their commands would fail, and what replaced each.
    """
    notes = TextFile(path=DatasetLocation.NOTES_CITING_RETIRED_NAMES).read()
    stale = CitedNames.in_text(text=notes).stale(shipped=ShippedModules.installed())
    give_notes(clone, text=notes)

    assert CitedNamesCheck().run(project_root=clone.project_root) == StepReport(
        line=CitedNamesLine.STALE.format(count=len(stale)),
        details=tuple(reference.to_line() for reference in stale),
    )


def test_without_notes_there_are_no_names_to_check(clone: ScratchRepository):
    """
    The row says so.
    """
    clone.remove_from_notes_branch(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
    )

    assert CitedNamesCheck().run(project_root=clone.project_root) == StepReport(
        line=CitedNamesLine.NO_NOTES
    )
