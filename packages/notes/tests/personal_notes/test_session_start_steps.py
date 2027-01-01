"""
Tests for :mod:`basstler.personal_notes.session_start_steps`: the row on the names the
notes cite.
"""

from __future__ import annotations


from basstler.document_references import CitedNames, ShippedModules
from basstler.locations import ProjectLocation
from basstler.personal_notes.session_start_steps import (
    CitedNamesCheck,
    CitedNamesLine,
)
from basstler.playbook.session_start import StepReport
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository


# %% the names the notes cite


def test_notes_naming_only_shipped_modules_and_skills_are_reported_current(
    notes_repository: ScratchRepository,
):
    """
    Nothing is listed.
    """
    assert CitedNamesCheck().run(
        project_root=notes_repository.project_root
    ) == StepReport(line=CitedNamesLine.CURRENT)


def test_every_name_the_notes_cite_that_is_no_longer_shipped_is_listed(
    notes_repository: ScratchRepository,
):
    """
    Notes outlive the release they were written against, so a session is told up front
    which of their commands would fail, and what replaced each.
    """
    notes = TextFile(path=DatasetLocation.NOTES_CITING_RETIRED_NAMES).read()
    stale = CitedNames.in_text(text=notes).stale(shipped=ShippedModules.installed())
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content=notes
    )

    assert CitedNamesCheck().run(
        project_root=notes_repository.project_root
    ) == StepReport(
        line=CitedNamesLine.STALE.format(count=len(stale)),
        details=tuple(reference.to_line() for reference in stale),
    )


def test_without_notes_there_are_no_names_to_check(notes_repository: ScratchRepository):
    """
    The row says so.
    """
    notes_repository.remove_from_notes_branch(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT
    )

    assert CitedNamesCheck().run(
        project_root=notes_repository.project_root
    ) == StepReport(line=CitedNamesLine.NO_NOTES)
