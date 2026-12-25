"""
What a session start does with the notes it fetched: write them and the session rules
into the project's local instructions, and say which names they cite are gone.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.document_references import CitedNames, ShippedModules
from basstler.locations import PluginLocation
from basstler.personal_notes.fetched_notes import NotesFetch
from basstler.playbook.local_instructions import LocalInstructionsSection
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.plugin_root import PluginRoot
from basstler.render_common import TemplatePage
from basstler.text_file import TextFile

# %% the session rules


@dataclass(frozen=True, kw_only=True)
class SessionRulesLoading(SessionStartStep):
    """
    Writes the rules every session using basstler's skills follows.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS

    @classproperty
    def summary_label(cls) -> str:
        return "session rules"

    def run(self, *, project_root: Path) -> StepReport | None:
        rules = PluginRoot.locate(environment=os.environ).path_of(
            location=PluginLocation.SESSION_RULES
        )
        if not rules.is_file():
            return None
        return StepReport(
            line=None,
            local_instructions=LocalInstructionsSection.SESSION_RULES.around(
                content=TextFile(path=rules).read()
            ),
        )


# %% the notes


class PersonalNotesTemplate(StrEnum):
    """
    The templates of what stands around the notes in the local instructions.
    """

    HEADER = "personal_notes_header.md.jinja"
    """
    The comment above the notes, saying where they are from and how to save them.
    """


class PersonalNotesLine(StrEnum):
    """
    What the personal notes row says.
    """

    LOADED = "loaded from '{branch}' ({notes_path}) on '{serving_remote}'"
    """
    The local instructions hold the notes.
    """

    NOT_FOUND = "not found"
    """
    The notes branch holds no notes.
    """


@dataclass(frozen=True, kw_only=True)
class PersonalNotesLoading(SessionStartStep):
    """
    Writes the personal notes, for the user to edit and save from there.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.WRITE_LOCAL_INSTRUCTIONS

    @classproperty
    def summary_label(cls) -> str:
        return "personal notes"

    def run(self, *, project_root: Path) -> StepReport:
        fetched = NotesFetch(project_root=project_root, is_already_made=True).answer()
        location = fetched.branch.location
        notes = fetched.whole_text_of(path=PurePosixPath(location.notes_path))
        if notes is None:
            return StepReport(line=PersonalNotesLine.NOT_FOUND)
        serving_remote = CredentialRedaction.from_environment().redacted(
            text=fetched.serving_remote
        )
        header = TemplatePage.render_named_template(
            template_name=PersonalNotesTemplate.HEADER.value,
            location=location,
            serving_remote=serving_remote,
        )
        section = LocalInstructionsSection.PERSONAL_NOTES.around(content=notes)
        return StepReport(
            line=PersonalNotesLine.LOADED.format(
                branch=location.branch,
                notes_path=location.notes_path,
                serving_remote=serving_remote,
            ),
            local_instructions=f"{header}\n{section}",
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
