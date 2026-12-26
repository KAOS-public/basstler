"""
The work that leaves no pull request behind: what the owner noted, and the days they wrote
in the repository of a paper.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import ConfigDict

from basstler.recommender.area_scope import RESEARCH_AREA_NAME, AreaScope
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.observations import PaperDay
from basstler.recommender.page_document import HasPageAnswer
from basstler.recommender.priority_policy import UNSET_LEFT_OUT
from basstler.recommender.private_inputs import (
    CalendarDayText,
    PrivateInputs,
    WorkDone,
)
from basstler.recommender.work_task import TaskKind

# %% what a note says


class NotedArea(StrEnum):
    """
    What noted work was for.
    """

    PHD = "phd"
    RESEARCH_SOFTWARE = "research_software"
    OWN_TOOLS = "own_tools"
    OTHER = "other"


class NotedKind(StrEnum):
    """
    What the owner did.
    """

    READ = "read"
    WRITE = "write"
    EXPERIMENT = "experiment"
    MEETING = "meeting"
    BUILD = "build"
    OTHER = "other"

    @property
    def task_kind(self) -> TaskKind | None:
        """
        The same as the lists know it, ``None`` for what they never offer.
        """
        return {
            NotedKind.READ: TaskKind.READ,
            NotedKind.WRITE: TaskKind.WRITE,
            NotedKind.EXPERIMENT: TaskKind.EXPERIMENT,
            NotedKind.BUILD: TaskKind.BUILD,
        }.get(self)


class NotedLength(StrEnum):
    """
    How long noted work took.
    """

    HOUR = "hour"
    HALF_DAY = "half_day"
    DAY = "day"

    @property
    def points(self) -> float:
        """
        What it counts towards the week, a whole day as much as a day's list may hold.
        """
        return {
            NotedLength.HOUR: 1.5,
            NotedLength.HALF_DAY: 6,
            NotedLength.DAY: 12,
        }[self]


class WorkNote(HasPageAnswer):
    """
    Work the owner noted by hand.
    """

    day: Annotated[date, CalendarDayText()]
    """
    When it was done.
    """

    area: NotedArea
    """
    What it was for.
    """

    kind: NotedKind
    """
    What the owner did.
    """

    length: NotedLength
    """
    How long it took.
    """

    text: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What it was, ``None`` when they wrote nothing.
    """


class WorkNotes(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.WORK_NOTES.name)
):
    """
    Every note, none before the first.
    """

    notes: tuple[WorkNote, ...] = ()
    """
    Each note.
    """


# %% what counts


class CountOrigin(StrEnum):
    """
    What says that a piece of work counts, in words the owner reads.
    """

    LOGGED = "done"
    NOTED = "noted by you"
    PAPER = "seen in the paper's repository"
    REVIEW = "your review on GitHub"
    LISTED = "finished, from your list"
    LANDED = "merged"


@dataclass(frozen=True, kw_only=True)
class CountedPiece:
    """
    Work that counts towards a week, with what says so.
    """

    done: WorkDone
    """
    The work, for one area.
    """

    origin: CountOrigin
    """
    What says so.
    """

    text: str | None = None
    """
    What it was, ``None`` when nothing says.
    """


@dataclass(frozen=True, kw_only=True)
class UnplannedWork:
    """
    The notes and the days on papers as points of the areas.
    """

    notes: WorkNotes
    """
    What the owner noted.
    """

    paper_days: tuple[PaperDay, ...]
    """
    The days they wrote in the repository of a paper.
    """

    scope: AreaScope
    """
    Which of the policy's areas are the PhD and the own tools.
    """

    def _area_name_of(self, *, area: NotedArea) -> str | None:
        """
        :param area: What a note says it was for.
        :return: The policy's area, ``None`` when it has none for it.
        """
        return {
            NotedArea.PHD: self.scope.phd_area_name,
            NotedArea.OWN_TOOLS: self.scope.tools_area_name,
            NotedArea.RESEARCH_SOFTWARE: (
                RESEARCH_AREA_NAME
                if RESEARCH_AREA_NAME in self.scope.policy.focus_area_names
                else None
            ),
        }.get(area)

    @property
    def pieces(self) -> tuple[CountedPiece, ...]:
        """
        Each note for one of the policy's areas, then each day on papers.
        """
        return (*self._noted_pieces(), *self._paper_pieces())

    def _noted_pieces(self) -> Iterator[CountedPiece]:
        """
        :return: Each note for one of the policy's areas.
        """
        for note in self.notes.notes:
            area_name = self._area_name_of(area=note.area)
            if area_name is None:
                continue
            yield CountedPiece(
                done=WorkDone(
                    focus_area_name=area_name,
                    day=note.day,
                    points=note.length.points,
                    task_kind=note.kind.task_kind,
                ),
                origin=CountOrigin.NOTED,
                text=note.text,
            )

    def _paper_pieces(self) -> Iterator[CountedPiece]:
        """
        :return: Half a day for each day with a commit to any paper, but for the days
            the owner noted work on the PhD themselves.
        """
        phd_area_name = self.scope.phd_area_name
        if phd_area_name is None:
            return
        noted_days = {
            note.day for note in self.notes.notes if note.area is NotedArea.PHD
        }
        for day in sorted({seen.day for seen in self.paper_days} - noted_days):
            yield CountedPiece(
                done=WorkDone(
                    focus_area_name=phd_area_name,
                    day=day,
                    points=NotedLength.HALF_DAY.points,
                    task_kind=TaskKind.WRITE,
                ),
                origin=CountOrigin.PAPER,
                text="Writing on a paper",
            )
