"""
The user's agentic loop setting, as their personal-notes branch holds it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from pydantic import PositiveInt

from basstler.class_property import classproperty
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.notes_document import NotesDocument, NotesDocumentStore

# %% the setting


class LoopSettings(NotesDocument):
    """
    Whether finished plan-item stages start the next stage's session, and how often.
    """

    enabled: bool = False
    """
    Whether a finished stage starts the next stage's session.
    """

    maximum_review_rounds: PositiveInt = 3
    """
    The most reviews one pull request gets in a loop; the resolve of the last one ends
    it.
    """


# %% the setting on the notes branch


@dataclass(frozen=True, kw_only=True)
class LoopSettingsStore(NotesDocumentStore[LoopSettings]):
    """
    Reads and writes the user's agentic loop setting on their notes branch.
    """

    @classproperty
    def document_path(cls) -> PurePosixPath:
        return PurePosixPath(PlanProjectLocation.AGENTIC_LOOP_SETTINGS)

    def read(self) -> LoopSettings:
        """
        :meth:`NotesDocumentStore.read`, with the defaults where no remote has the notes
        branch.

        :raises GitCommandFailed: If a remote cannot say whether it has the branch.
        """
        if self.branch.fetch_unless_absent() is None:
            return LoopSettings()
        return self.read_fetched()
