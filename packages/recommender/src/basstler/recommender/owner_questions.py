"""
What only the owner can answer about their work: what becomes of a goal that passed or
cannot be met, whether work is over or a day is real, and how a begun piece ends.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.goal_outlook import GoalOutlook
from basstler.recommender.goals import GoalState
from basstler.recommender.observations import ObservationCertainty
from basstler.recommender.open_work import OpenWork
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.recommender.work_state import WorkState

# %% one question


@dataclass(frozen=True, kw_only=True)
class OwnerQuestion:
    """
    One question about a piece of work or a goal.
    """

    kind: QuestionKind
    """
    What it settles.
    """

    title: str
    """
    What it is about, in plain words.
    """

    work: WorkReference | None = None
    """
    The work, ``None`` for a question about a goal.
    """

    goal_identifier: str | None = None
    """
    The goal, ``None`` for a question about a piece of work.
    """

    day: date | None = None
    """
    The day it is about, ``None`` without one.
    """

    proof_text: str | None = None
    """
    What makes it worth asking, ``None`` when nothing had to be found.
    """

    proof_url: str | None = None
    """
    Where that can be seen, ``None`` without a page.
    """


# %% all of them


@dataclass(frozen=True, kw_only=True)
class OwnerQuestions:
    """
    Every question the state of the work raises.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say.
    """

    tasks: tuple[AssessedTask, ...]
    """
    Everything the owner can do now, what is kept off the list included.
    """

    benefit_order: BenefitOrder
    """
    The order naming the begun piece that helps most.
    """

    outlooks: tuple[GoalOutlook, ...]
    """
    How everything the owner aims at stands.
    """

    listed_names: frozenset[str]
    """
    The name of each piece of work on the day's list.
    """

    def about_open_work(self, *, open_work: OpenWork) -> Iterator[OwnerQuestion]:
        """
        :param open_work: All the open work.
        :return: What becomes of each aim that passed or cannot be met, whether each
            undecided goal goes on, whether each piece with a sign of
            an end is over, whether each day only a sentence names is real, then whether
            the begun piece that helps most of those not listed is finished or closed.
        """
        yield from self._about_passed_days()
        yield from self._about_aims_out_of_reach()
        for goal in self.knowledge.goals.goals:
            if goal.state is GoalState.UNDECIDED:
                yield OwnerQuestion(
                    kind=QuestionKind.DECISION,
                    title=goal.title,
                    goal_identifier=goal.identifier,
                    day=goal.deadline,
                )
        title_by_name = {
            WorkReferenceText().caseless_name_of(reference=piece.work): piece.title
            for piece in open_work.pieces
        }
        yield from self._about_ends(title_by_name=title_by_name)
        yield from self._about_days(title_by_name=title_by_name)
        yield from self._about_begun_piece()

    def _about_passed_days(self) -> Iterator[OwnerQuestion]:
        """
        :return: What becomes of each goal and of each result wanted of open work whose
            last day passed.
        """
        day = self.benefit_order.day
        for goal in self.knowledge.goals.goals:
            if goal.state is GoalState.ACTIVE and goal.deadline < day:
                yield OwnerQuestion(
                    kind=QuestionKind.GOAL_PASSED,
                    title=goal.title,
                    goal_identifier=goal.identifier,
                    day=goal.deadline,
                )
        for task in self.tasks:
            wanted = self.knowledge.commitments.by_work_name.get(task.work_name)
            if (
                wanted is None
                or wanted.day is None
                or wanted.day >= day
                or task.is_never_listed
                or (task.absence_reason is not None and task.absence_reason.is_over)
            ):
                continue
            yield OwnerQuestion(
                kind=QuestionKind.GOAL_PASSED,
                title=wanted.result_text or task.plain_title,
                work=task.work_reference,
                day=wanted.day,
            )

    def _about_aims_out_of_reach(self) -> Iterator[OwnerQuestion]:
        """
        :return: What gives way of each goal and each result wanted that can no longer
            be met.
        """
        for outlook in self.outlooks:
            if outlook.can_still_be_met or not outlook.aim.is_result_wanted:
                continue
            goal, commitment = outlook.aim.goal, outlook.aim.commitment
            yield OwnerQuestion(
                kind=QuestionKind.GOAL_CANNOT_BE_MET,
                title=outlook.aim.title,
                work=None if commitment is None else commitment.work,
                goal_identifier=None if goal is None else goal.identifier,
                day=outlook.aim.deadline,
                proof_text=f"{outlook.pace_finding.standing_text}.",
            )

    def _about_ends(self, *, title_by_name: dict[str, str]) -> Iterator[OwnerQuestion]:
        """
        :param title_by_name: The title of each open piece of work.
        :return: Whether each of them with a likely end is over.
        """
        for work_name, title in title_by_name.items():
            end = self.knowledge.aims.end_of(work_name=work_name)
            if end is not None and end.certainty is ObservationCertainty.LIKELY:
                yield OwnerQuestion(
                    kind=QuestionKind.FINISHED,
                    title=title,
                    work=self.knowledge.observations.work_by_name[work_name].work,
                    proof_text=end.proof_text,
                    proof_url=end.proof_url,
                )

    def _about_days(self, *, title_by_name: dict[str, str]) -> Iterator[OwnerQuestion]:
        """
        :param title_by_name: The title of each open piece of work.
        :return: Whether each day to come that a sentence of theirs names is real, none
            the owner answered and none for work they gave a day.
        """
        for work_name, title in title_by_name.items():
            observed = self.knowledge.observations.work_by_name.get(work_name)
            correction = self.knowledge.correction_by_work_name.get(work_name)
            if (
                observed is None
                or (correction is not None and correction.deadline is not None)
                or self.knowledge.aims.commitment_of(
                    work_name=work_name, day=self.benefit_order.day
                )
                is not None
            ):
                continue
            for named in observed.dates:
                if (
                    named.day < self.benefit_order.day
                    or self.knowledge.page_answers.has_answer_about_day(
                        work_name=work_name, about_day=named.day
                    )
                ):
                    continue
                yield OwnerQuestion(
                    kind=QuestionKind.REAL_DATE,
                    title=title,
                    work=observed.work,
                    day=named.day,
                    proof_text=named.text,
                    proof_url=named.url,
                )

    def _about_begun_piece(self) -> Iterator[OwnerQuestion]:
        """
        :return: Whether the piece that helps most of those put off again and again is
            finished or closed, else of those begun and not listed; none without one.
        """
        put_off = [
            task
            for task in self.tasks
            if task.absence_reason is AbsenceReason.ASKED_ABOUT
            and not task.is_never_listed
        ]
        begun = [
            task
            for task in self.tasks
            if task.state is WorkState.HALF_FINISHED
            and task.is_listable
            and task.is_known_useful
            and task.work_name not in self.listed_names
        ]
        for task in self.benefit_order.arrange(tasks=put_off or begun)[:1]:
            yield OwnerQuestion(
                kind=QuestionKind.FINISH_OR_CLOSE,
                title=task.plain_title,
                work=task.work_reference,
            )
