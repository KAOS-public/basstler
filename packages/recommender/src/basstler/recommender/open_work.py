"""
All the open work, by how far it is from an end and by area.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.observations import ObservedWork
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_state import WorkState

# %% one piece


@dataclass(frozen=True, kw_only=True)
class OpenPiece:
    """
    One piece of open work.
    """

    work: WorkReference
    """
    The work.
    """

    title: str
    """
    What it is, its name where nothing says.
    """

    state: WorkState
    """
    How far it is from an end.
    """

    focus_area_name: str | None
    """
    The area it is for, ``None`` when nothing says.
    """


# %% all of them


@dataclass(frozen=True, kw_only=True)
class OpenWork:
    """
    What the owner can do now together with what only the last look saw.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say.
    """

    tasks: tuple[AssessedTask, ...]
    """
    Everything the owner can do now, what is kept off the list included.
    """

    day: date
    """
    The day it is looked at.
    """

    @cached_property
    def pieces(self) -> tuple[OpenPiece, ...]:
        """
        Each piece that is neither over nor set aside.
        """
        task_names = {task.work_name for task in self.tasks}
        return (
            *(
                OpenPiece(
                    work=task.work_reference,
                    title=task.plain_title,
                    state=task.state,
                    focus_area_name=task.focus_area_name,
                )
                for task in self.tasks
                if not task.is_never_listed
                and not (
                    task.absence_reason is not None and task.absence_reason.is_over
                )
            ),
            *(
                self._piece_of(work_name=work_name, observed=observed)
                for work_name, observed in self._observed_open()
                if work_name not in task_names
            ),
        )

    @property
    def count_by_state(self) -> dict[WorkState, int]:
        """
        How many pieces are in each state.
        """
        counts = Counter(piece.state for piece in self.pieces)
        return {state: counts[state] for state in WorkState}

    @property
    def count_by_area(self) -> dict[str | None, dict[WorkState, int]]:
        """
        The same for each area, ``None`` standing for work of no known area.
        """
        counts = Counter((piece.focus_area_name, piece.state) for piece in self.pieces)
        area_names = dict.fromkeys(piece.focus_area_name for piece in self.pieces)
        return {
            area_name: {state: counts[area_name, state] for state in WorkState}
            for area_name in area_names
        }

    def _observed_open(self) -> Iterator[tuple[str, ObservedWork]]:
        """
        :return: The name and what was seen of each piece of work not known to be over.
        """
        aims = self.knowledge.aims
        ended_names = {
            *self.knowledge.verdicts.by_work_name,
            *self.knowledge.done_day_by_work_name,
        }
        for work_name, observed in self.knowledge.observations.work_by_name.items():
            correction = self.knowledge.correction_by_work_name.get(work_name)
            held_reason = aims.held_reason_of(work_name=work_name)
            if (
                work_name in ended_names
                or aims.certain_end_of(work_name=work_name) is not None
                or (correction is not None and correction.set_aside is not None)
                or (held_reason is not None and held_reason.is_over)
            ):
                continue
            yield work_name, observed

    def _piece_of(self, *, work_name: str, observed: ObservedWork) -> OpenPiece:
        """
        :param work_name: The name of work that is no task now.
        :param observed: What was seen of it.
        :return: The piece it is.
        """
        correction = self.knowledge.correction_by_work_name.get(work_name)
        corrected_area_name = None if correction is None else correction.focus_area_name
        return OpenPiece(
            work=observed.work,
            title=observed.title or work_name,
            state=self.knowledge.aims.state_of(
                work_name=work_name,
                goals=self.knowledge.goals_stepped_to(
                    work_name=work_name, day=self.day
                ),
                is_begun=False,
                day=self.day,
            ),
            focus_area_name=corrected_area_name
            or self.knowledge.planned_area_of(
                work=observed.work, label=observed.focus_area_name
            ),
        )
