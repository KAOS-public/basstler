"""
What a person said no to of what plan checks reported, kept on the notes branch.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from basstler.personal_notes.branch import NotesEdit
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.notes_document import NotesDocument
from basstler.plan.plan_check.finding import HasFingerprint
from basstler.text_file import TextFile

# %% the document


class PlanCheckAnswers(NotesDocument):
    """
    The reports a person said no to.
    """

    dismissed: tuple[str, ...] = ()
    """
    The fingerprint of each, which changes with its evidence.
    """

    def unanswered[ReportType: HasFingerprint](
        self, *, reports: Sequence[ReportType]
    ) -> tuple[ReportType, ...]:
        """
        :param reports: What a check reports.
        :return: Those not dismissed.
        """
        return tuple(
            report for report in reports if report.fingerprint not in self.dismissed
        )

    def unknown(
        self, *, fingerprints: Sequence[str], reports: Sequence[HasFingerprint]
    ) -> tuple[str, ...]:
        """
        :param fingerprints: What a person says no to.
        :param reports: Everything a check reports.
        :return: Those that name neither a report nor one already dismissed.
        """
        known = {*self.dismissed, *(report.fingerprint for report in reports)}
        return tuple(text for text in fingerprints if text not in known)


# %% adding to it


@dataclass(frozen=True, kw_only=True)
class Dismissal(NotesEdit):
    """
    Adds reports to those said no to.
    """

    fingerprints: tuple[str, ...]
    """
    The fingerprints of the reports.
    """

    def apply(self, *, root: Path) -> None:
        path = root / PlanProjectLocation.PLAN_CHECK_ANSWERS
        dismissed = PlanCheckAnswers.from_file(path=path).dismissed
        TextFile(path=path).write(
            text=PlanCheckAnswers(
                dismissed=tuple(dict.fromkeys((*dismissed, *self.fingerprints)))
            ).render()
        )
