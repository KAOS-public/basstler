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
from basstler.document_references import CitedNames, ShippedModules
from basstler.git.branch import Branch
from basstler.git.local_repository import LocalRepository
from basstler.locations import FileSuffix, PluginLocation
from basstler.personal_notes.fetched_notes import NotesFetch
from basstler.personal_notes.locations import PersonalNotesProjectLocation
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
        return SessionStartPhase.WRITE_LOCAL_FILES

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


class LocalInstructionsTemplate(StrEnum):
    """
    The templates of what the local instructions hold beside what was saved.
    """

    PERSONAL_NOTES_HEADER = "personal_notes_header.md.jinja"
    """
    The comment above the notes, saying where they are from and how to save them.
    """

    PROGRESS_HEADER = "pull_request_progress_header.md.jinja"
    """
    The comment above the progress of the branch's pull request, saying the same.
    """

    FIRST_PROGRESS = "first_pull_request_progress.md.jinja"
    """
    What stands in place of progress not saved yet.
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
        return SessionStartPhase.WRITE_LOCAL_FILES

    @classproperty
    def summary_label(cls) -> str:
        return "personal notes"

    def run(self, *, project_root: Path) -> StepReport:
        fetched = NotesFetch(project_root=project_root, is_already_made=True).answer()
        location = fetched.branch.location
        notes = fetched.whole_text_of(path=PurePosixPath(location.notes_path))
        if notes is None:
            return StepReport(line=PersonalNotesLine.NOT_FOUND)
        header = TemplatePage.render_named_template(
            template_name=LocalInstructionsTemplate.PERSONAL_NOTES_HEADER.value,
            location=location,
            serving_remote=fetched.shown_serving_remote,
        )
        section = LocalInstructionsSection.PERSONAL_NOTES.around(content=notes)
        return StepReport(
            line=PersonalNotesLine.LOADED.format(
                branch=location.branch,
                notes_path=location.notes_path,
                serving_remote=fetched.shown_serving_remote,
            ),
            local_instructions=f"{header}\n{section}",
        )


# %% the progress of the branch's pull request


@dataclass(frozen=True, kw_only=True)
class ProgressNote:
    """
    The note a branch's pull request keeps its plan, progress and next steps in.
    """

    branch: Branch[LocalRepository]
    """
    The pull request's branch.
    """

    @classmethod
    def of_checkout(
        cls, *, repository: LocalRepository, notes_branch_name: str
    ) -> ProgressNote | None:
        """
        :param repository: The repository of the checkout.
        :param notes_branch_name: The branch the notes are on, which has no pull request.
        :return: The note of the checked out branch, ``None`` where that is no branch,
            the default one or the notes'.
        """
        checked_out = Branch(
            repository=repository, name=repository.git.checked_out_branch()
        )
        without_note = ("", repository.default_branch.name, notes_branch_name)
        return None if checked_out.name in without_note else cls(branch=checked_out)

    @property
    def path(self) -> PurePosixPath:
        """
        Its path from the notes branch's root.
        """
        return PurePosixPath(
            PersonalNotesProjectLocation.PULL_REQUEST_PROGRESS,
            f"{self.branch.name}{FileSuffix.MARKDOWN}",
        )


class PullRequestProgressLine(StrEnum):
    """
    What the pull request progress row says.
    """

    LOADED = "loaded for branch '{branch}' ({path})"
    """
    The local instructions hold the branch's saved progress.
    """

    NOT_SAVED = "no saved progress yet for branch '{branch}' - scaffold written"
    """
    They hold a section to start it in.
    """

    NOT_APPLICABLE = "not applicable (no current PR on this branch)"
    """
    What is checked out has no pull request of its own.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestProgressLoading(SessionStartStep):
    """
    Writes the progress of the branch's pull request, for the session to go on from and
    keep up to date.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.WRITE_LOCAL_FILES

    @classproperty
    def summary_label(cls) -> str:
        return "PR progress"

    def run(self, *, project_root: Path) -> StepReport:
        fetched = NotesFetch(project_root=project_root, is_already_made=True).answer()
        location = fetched.branch.location
        note = ProgressNote.of_checkout(
            repository=LocalRepository(git=fetched.branch.git),
            notes_branch_name=location.branch,
        )
        if note is None:
            return StepReport(line=PullRequestProgressLine.NOT_APPLICABLE)
        header = TemplatePage.render_named_template(
            template_name=LocalInstructionsTemplate.PROGRESS_HEADER.value,
            # A branch may be named like the end of the comment the header is.
            branch=note.branch.name.replace("-->", ""),
            path=note.path,
            location=location,
            serving_remote=fetched.shown_serving_remote,
        )
        saved = fetched.whole_text_of(path=note.path)
        line = PullRequestProgressLine.LOADED
        if saved is None:
            line = PullRequestProgressLine.NOT_SAVED
            saved = TemplatePage.render_named_template(
                template_name=LocalInstructionsTemplate.FIRST_PROGRESS.value
            )
        section = LocalInstructionsSection.PULL_REQUEST_PROGRESS.around(content=saved)
        return StepReport(
            line=line.format(branch=note.branch.name, path=note.path),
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
