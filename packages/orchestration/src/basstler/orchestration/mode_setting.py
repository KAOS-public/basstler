"""
The orchestration mode a repository sets on its notes branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.orchestration.delegation import OrchestrationMode
from basstler.orchestration.locations import OrchestrationProjectLocation
from basstler.plan.notes_document import NotesDocument, NotesDocumentStore
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which reports a setting that was not checked.
"""

# %% the setting


class OrchestrationModeSetting(NotesDocument):
    """
    The mode a repository's orchestrations run in, as its notes branch holds it.
    """

    mode: OrchestrationMode = OrchestrationMode.PRODUCTION
    """
    The mode; :attr:`OrchestrationMode.PRODUCTION` until the repository sets another.
    """


class ModeSettingNotice(StrEnum):
    """
    What a reader of the setting is told beside the mode it got.
    """

    NOT_CHECKED = (
        "The repository's orchestration mode was not checked: no remote has its notes"
        " branch. Production applies."
    )
    """
    The notes branch could not be fetched, so the stricter mode applies.
    """


# %% the store


@dataclass(frozen=True)
class OrchestrationModeStore(NotesDocumentStore[OrchestrationModeSetting]):
    """
    Reads and writes a repository's orchestration mode on its notes branch.
    """

    @classproperty
    def document_path(cls) -> PurePosixPath:
        return PurePosixPath(OrchestrationProjectLocation.MODE_SETTING)

    def mode_in_force(self) -> OrchestrationMode:
        """
        Fetch the notes branch, then read the repository's mode.

        :return: The mode the notes branch holds; :attr:`OrchestrationMode.PRODUCTION`
            when it holds none, or when no remote has the branch, which is reported.
        """
        if self.branch.fetch_if_present() is None:
            logger.warning(ModeSettingNotice.NOT_CHECKED)
            return OrchestrationMode.PRODUCTION
        return self.read_fetched().mode
