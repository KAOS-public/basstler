"""
What a session start does with the notes it fetched.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.document_references import CitedNames, ShippedModules
from basstler.personal_notes.fetched_notes import NotesFetch
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)

# %% the names the notes cite


class CitedNamesLine(StrEnum):
    """
    What the cited names row says.
    """

    NO_NOTES = "not applicable (no personal notes)"
    """
    There are no notes to read.
    """

    CURRENT = "every module and skill the notes name is shipped"
    """
    Every name the notes cite is of this release.
    """

    STALE = (
        "{count} name(s) in the notes are no longer shipped - correct them between the "
        "notes markers in CLAUDE.local.md, then run save-personal-notes.sh:"
    )
    """
    Some names are not, each listed below the row.
    """


@dataclass(frozen=True, kw_only=True)
class CitedNamesCheck(SessionStartStep):
    """
    Says which modules and skills the notes name that this release does not ship, as
    notes outlive the release they were written against.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "cited names"

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        :attr:`SessionStartStep.outlasts_deadline`, as it reads only the clone.
        """
        return True

    def run(self, *, project_root: Path) -> StepReport:
        fetched = NotesFetch(project_root=project_root, is_already_made=True).answer()
        notes = fetched.text_of(path=PurePosixPath(fetched.branch.location.notes_path))
        if notes is None:
            return StepReport(line=CitedNamesLine.NO_NOTES)
        stale = CitedNames.in_text(text=notes).stale(shipped=ShippedModules.installed())
        if not stale:
            return StepReport(line=CitedNamesLine.CURRENT)
        return StepReport(
            line=CitedNamesLine.STALE.format(count=len(stale)),
            details=tuple(reference.to_line() for reference in stale),
        )
