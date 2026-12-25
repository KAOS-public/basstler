"""
What becomes of open work: whether it is aimed at a result, begun, or an idea, and what
ended or holds it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from functools import cached_property

from basstler.recommender.absence import AbsenceReason
from basstler.recommender.commitments import Commitment, Commitments
from basstler.recommender.goals import Goal, Goals, GoalState
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
)
from basstler.recommender.page_answers import EndingOption, PageAnswers
from basstler.recommender.private_inputs import Corrections

# %% the states


class WorkState(StrEnum):
    """
    How far open work is from an end; every piece is in exactly one state.
    """

    AIMED = "aimed"
    """
    It belongs to an active goal, or the owner gave it a result and a day.
    """

    HALF_FINISHED = "half_finished"
    """
    Somebody began it, and nothing aims it.
    """

    IDEA = "idea"
    """
    Nobody began it, and nothing aims it.
    """


# %% what is known


@dataclass(frozen=True, kw_only=True)
class WorkAims:
    """
    What the owner aims at, and what was seen of the rest.

    Work is named by its :attr:`~basstler.recommender.private_inputs.HasWorkReference.work_name`.
    """

    goals: Goals
    """
    The goals.
    """

    commitments: Commitments
    """
    The results wanted by a day.
    """

    observations: Observations
    """
    What the last look saw.
    """

    corrections: Corrections
    """
    What the owner corrects of it.
    """

    page_answers: PageAnswers = PageAnswers()
    """
    What they answered on the page.
    """

    @cached_property
    def goals_by_work_name(self) -> dict[str, tuple[Goal, ...]]:
        """
        The goals each piece of work belongs to, whatever their state.
        """
        goals: dict[str, tuple[Goal, ...]] = {}
        for goal in self.goals.goals:
            for work_name in goal.work_names:
                goals[work_name] = (*goals.get(work_name, ()), goal)
        return goals

    def active_goals_of(self, *, work_name: str, day: date) -> tuple[Goal, ...]:
        """
        :param work_name: A piece of work.
        :param day: The day it is looked at.
        :return: The goals aimed at then that it belongs to, in the file's order.
        """
        return tuple(
            goal
            for goal in self.goals_by_work_name.get(work_name, ())
            if goal.is_aimed_at_on(day=day)
        )

    def commitment_of(self, *, work_name: str, day: date) -> Commitment | None:
        """
        :param work_name: A piece of work.
        :param day: The day it is looked at.
        :return: The result wanted of it by a day that has not passed, ``None`` without
            such a day.
        """
        commitment = self.commitments.by_work_name.get(work_name)
        if commitment is None or commitment.day is None or commitment.day < day:
            return None
        return commitment

    def was_ever_aimed(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether an active goal or a result wanted by a day holds it, also after
            its last day.
        """
        commitment = self.commitments.by_work_name.get(work_name)
        return (commitment is not None and commitment.day is not None) or any(
            goal.state is GoalState.ACTIVE
            for goal in self.goals_by_work_name.get(work_name, ())
        )

    def state_of(self, *, work_name: str, is_begun: bool, day: date) -> WorkState:
        """
        :param work_name: A piece of open work.
        :param is_begun: Whether the work itself says that it is begun; a begun state
            that was observed counts too.
        :param day: The day it is looked at.
        :return: Its state.
        """
        if (
            self.active_goals_of(work_name=work_name, day=day)
            or self.commitment_of(work_name=work_name, day=day) is not None
        ):
            return WorkState.AIMED
        observed = self.observations.work_by_name.get(work_name)
        if self._is_put_back(work_name=work_name):
            return WorkState.IDEA
        if is_begun or (observed is not None and observed.is_started):
            return WorkState.HALF_FINISHED
        return WorkState.IDEA

    def _is_put_back(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether the owner last said that it is an idea again, and nobody changed
            it on a later day.
        """
        ending = self.page_answers.last_ending_of(work_name=work_name)
        if ending is None or ending.option != EndingOption.LATER:
            return False
        observed = self.observations.work_by_name.get(work_name)
        last_change = None if observed is None else observed.last_real_change
        return last_change is None or last_change <= ending.answered_at.date()

    def end_of(self, *, work_name: str) -> ObservedEnd | None:
        """
        :param work_name: A piece of work.
        :return: The sign that it is over, ``None`` without one or when the owner said
            on the day it was seen or later that the work is still open.
        """
        observed = self.observations.work_by_name.get(work_name)
        if observed is None or observed.end is None:
            return None
        still_open_on = self._still_open_on_by_work_name.get(work_name)
        if still_open_on is not None and observed.end.seen_at <= still_open_on:
            return None
        return observed.end

    def certain_end_of(self, *, work_name: str) -> ObservedEnd | None:
        """
        :param work_name: A piece of work.
        :return: :meth:`end_of` when it is certain, else ``None``.
        """
        end = self.end_of(work_name=work_name)
        if end is None or end.certainty is ObservationCertainty.LIKELY:
            return None
        return end

    @cached_property
    def _still_open_on_by_work_name(self) -> dict[str, date]:
        """
        The day the owner last said that a piece of work is not over.
        """
        return {
            correction.work_name: correction.still_open_on
            for correction in self.corrections.corrections
            if correction.still_open_on is not None
        }

    def held_reason_of(self, *, work_name: str) -> AbsenceReason | None:
        """
        :param work_name: A piece of work.
        :return: Why its goals keep it off every list, ``None`` when it has none or
            something aims it or did until its last day.
        """
        if self.was_ever_aimed(work_name=work_name):
            return None
        goal_states = {
            goal.state for goal in self.goals_by_work_name.get(work_name, ())
        }
        if GoalState.HELD in goal_states:
            return AbsenceReason.ANSWER_OWED
        if GoalState.UNDECIDED in goal_states:
            return AbsenceReason.GOAL_UNDECIDED
        if GoalState.DROPPED in goal_states:
            return AbsenceReason.GOAL_DROPPED
        return None
