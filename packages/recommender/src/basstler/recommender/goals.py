"""
What the owner wants done by a day, and the work it takes.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from enum import StrEnum
from functools import reduce
from typing import Annotated

import pydantic
from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.exceptions import HeldGoalNotFound
from basstler.recommender.held_work import HeldWorks
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_answers import (
    DecisionOption,
    GoalPassedOption,
    PageAnswers,
    QuestionAnswer,
)
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, NamedPolicyEntry
from basstler.recommender.private_inputs import CalendarDayText, PrivateInputs
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText

# %% one goal


class GoalFit(StrEnum):
    """
    Whether a goal's open work fits before its deadline.
    """

    YES = "yes"
    TIGHT = "tight"
    NO = "no"


class WorkResult(StrEnum):
    """
    What work brought to an end leaves behind.
    """

    PAPER = "paper"
    THESIS = "thesis"
    DEMO = "demo"
    EXPERIMENT = "experiment"
    BENCHMARK = "benchmark"
    INSIGHT = "insight"
    VERDICT = "verdict"
    TOOL = "tool"


class GoalState(StrEnum):
    """
    Whether the owner goes after a goal.
    """

    ACTIVE = "active"
    """
    Its work is aimed at it.
    """

    UNDECIDED = "undecided"
    """
    Its work is held until they decide.
    """

    DROPPED = "dropped"
    """
    Its work is held for good.
    """

    HELD = "held"
    """
    Its work is held until the owner answers a question about it on another page.
    """

    ENDED = "ended"
    """
    It was brought to an end; what is left of its work belongs to it no more.
    """


STATE_BY_DECISION: dict[str, GoalState] = {
    DecisionOption.YES: GoalState.ACTIVE,
    DecisionOption.NO: GoalState.DROPPED,
}
"""
What an answer makes of an undecided goal, which any other answer leaves undecided.
"""

STATE_ONCE_PASSED: dict[str, GoalState] = {
    GoalPassedOption.ENDED: GoalState.ENDED,
    GoalPassedOption.DROPPED: GoalState.DROPPED,
}
"""
What an answer makes of a goal whose last day passed, which a new day keeps as it was.
"""


class Goal(NamedPolicyEntry):
    """
    One thing the owner wants done by a day.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its short name, which no other goal has.
    """

    title: str
    """
    What it is, in plain words.
    """

    focus_area_name: Annotated[str, Field(alias="area")]
    """
    The area it is for.
    """

    deadline: Annotated[date, CalendarDayText()]
    """
    Its last day.
    """

    works: tuple[WorkNamedInFile, ...] = ()
    """
    All the work it takes, none while nothing is planned for it.
    """

    reserve_days: pydantic.NonNegativeInt = 0
    """
    The working days before :attr:`deadline` kept free for what goes wrong.
    """

    state: GoalState = GoalState.ACTIVE
    """
    Whether the owner goes after it.
    """

    result: Annotated[WorkResult | None, UNSET_LEFT_OUT] = None
    """
    What it leaves behind, ``None`` while nobody said.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier

    def is_aimed_at_on(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether the owner goes after it then; a last day that passed ends that.
        """
        return self.state is GoalState.ACTIVE and day <= self.deadline

    @property
    def work_names(self) -> tuple[str, ...]:
        """
        The name of each of :attr:`works`, the same in whichever letter case.
        """
        return tuple(
            dict.fromkeys(
                WorkReferenceText().caseless_name_of(reference=work)
                for work in self.works
            )
        )

    def decided_by(self, *, answer: QuestionAnswer | None) -> Goal:
        """
        :param answer: The owner's last answer on whether they go after it, ``None``
            without one.
        :return: The goal, one that is undecided as they decided.
        """
        if self.state is not GoalState.UNDECIDED or answer is None:
            return self
        return replace(
            self, state=STATE_BY_DECISION.get(answer.option, GoalState.UNDECIDED)
        )

    def changed_by(self, *, answer: QuestionAnswer) -> Goal:
        """
        :param answer: What the owner said becomes of a goal that passed or cannot be
            met.
        :return: The goal with its new day or state, unchanged when the answer is about
            another last day than it has.
        """
        if answer.about_day != self.deadline:
            return self
        return replace(
            self,
            deadline=answer.new_day or self.deadline,
            state=STATE_ONCE_PASSED.get(answer.option, self.state),
        )

    def held_by(self, *, held: HeldWorks) -> Goal:
        """
        :param held: What waits for an answer asked for elsewhere.
        :return: The goal, held when an active one is among that.
        """
        if (
            self.state is not GoalState.ACTIVE
            or self.identifier not in held.goal_identifiers
        ):
            return self
        return replace(self, state=GoalState.HELD)


# %% the file


class Goals(PrivateInputs, config=ConfigDict(title=PrivateInputFile.GOALS.name)):
    """
    Every goal, decided or not.
    """

    goals: Annotated[
        tuple[Goal, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them.
    """

    def decided_by(self, *, answers: PageAnswers) -> Goals:
        """
        :param answers: What the owner answered on the page.
        :return: The goals as they decided about each since.
        """
        return Goals(
            goals=tuple(
                reduce(
                    lambda changed, answer: changed.changed_by(answer=answer),
                    answers.changes_of_goal(goal_identifier=goal.identifier),
                    goal.decided_by(
                        answer=answers.last_decision_about(
                            goal_identifier=goal.identifier
                        )
                    ),
                )
                for goal in self.goals
            )
        )

    def held_by(self, *, held: HeldWorks) -> Goals:
        """
        :param held: What waits for an answer asked for elsewhere.
        :raises HeldGoalNotFound: If it names a goal that is not here.
        :return: The goals, those among it held.
        """
        unknown = held.goal_identifiers - {goal.identifier for goal in self.goals}
        if unknown:
            raise HeldGoalNotFound(goal_identifiers=tuple(sorted(unknown)))
        return Goals(goals=tuple(goal.held_by(held=held) for goal in self.goals))
