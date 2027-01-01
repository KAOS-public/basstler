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
from basstler.recommender.awaited_work import AwaitedWorkFinder
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.goal_outlook import GoalOutlook
from basstler.recommender.goals import GoalState
from basstler.recommender.observations import ObservationCertainty
from basstler.recommender.open_work import OpenWork
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.extra_work import ExtraWorkTask
from basstler.recommender.snoozed_work import ReturnCondition, ReturnEvent
from basstler.recommender.wording import FullDay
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

    is_landing_proven: bool = False
    """
    Whether the proof shows that the whole of the work was merged where it ends up.
    """

    holds_off_entry: bool = False
    """
    Whether the work would be on the day's list if the answer were known to be no.
    """

    returns_after: ReturnCondition | None = None
    """
    What work put off most likely waits for, ``None`` for any other question.
    """

    preference_identifier: str | None = None
    """
    The preference, ``None`` for a question about none.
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

    held_off_names: tuple[str, ...]
    """
    The name of each piece that would be on the day's list if it were surely open, in
    its order.
    """

    next_held_off_names: tuple[str, ...]
    """
    The name of each that would be once the day's own is done, in its order, then of
    each that waits for an answer already.
    """

    days_until_done_is_asked: int = 7
    """
    How long the owner's plan may still call open what they did before they are asked.
    """

    days_until_preference_is_asked: int = 56
    """
    How long a preference without an end holds before the owner is asked about it.
    """

    def about_open_work(self, *, open_work: OpenWork) -> Iterator[OwnerQuestion]:
        """
        :param open_work: All the open work.
        :return: Every question, those first whose answer changes today's or tomorrow's
            list.
        """
        yield from self._about_missing_sentences(open_work=open_work)
        yield from self._about_awaited_work()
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
        yield from self._about_done_work()
        yield from self._about_ends(title_by_name=title_by_name)
        yield from self._about_days(title_by_name=title_by_name)
        yield from self._about_preferences()
        yield from self._about_begun_piece()

    def _about_awaited_work(self) -> Iterator[OwnerQuestion]:
        """
        :return: Which work each task waits for that the owner put off until something
            else happened, with what they wrote; their word that it did where nothing
            seen fits, and once for work that waits for each other.
        """
        finder = AwaitedWorkFinder(knowledge=self.knowledge)
        names_asked_about: frozenset[str] = frozenset()
        for task in self.tasks:
            if task.absence_reason is not AbsenceReason.WAITS_FOR_OTHER_WORK:
                continue
            put_off = self.knowledge.snoozed.last_about(work_name=task.work_name)
            waiting = self.knowledge.names_waiting_for(work_name=task.work_name)
            if task.work_name in waiting and task.work_name not in names_asked_about:
                names_asked_about |= waiting
                yield OwnerQuestion(
                    kind=QuestionKind.WAITS_FOR,
                    title=task.plain_title,
                    work=task.work_reference,
                    returns_after=ReturnCondition(
                        work=put_off.returns_after.work, event=ReturnEvent.ASKED
                    ),
                )
            if not put_off.lacks_condition:
                continue
            yield OwnerQuestion(
                kind=QuestionKind.WAITS_FOR,
                title=task.plain_title,
                work=task.work_reference,
                proof_text=put_off.waits_for,
                returns_after=finder.proposal_for(put_off=put_off)
                or ReturnCondition(event=ReturnEvent.ASKED),
            )

    def _about_preferences(self) -> Iterator[OwnerQuestion]:
        """
        :return: Whether each preference without an end still holds that was stated
            :attr:`days_until_preference_is_asked` ago, once.
        """
        day = self.benefit_order.day
        for preference in self.knowledge.preferences_on(day=day):
            if (
                preference.last_day is not None
                or preference.stated_on is None
                or preference.page_answer is None
                or (day - preference.stated_on).days
                < self.days_until_preference_is_asked
            ):
                continue
            identifier = preference.page_answer.identifier
            if (
                self.knowledge.page_answers.last_answer_about_preference(
                    identifier=identifier
                )
                is None
            ):
                yield OwnerQuestion(
                    kind=QuestionKind.STILL_WANTED,
                    title=preference.text,
                    preference_identifier=identifier,
                    proof_text=(
                        f"You said so on {FullDay(day=preference.stated_on).text}."
                    ),
                )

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

    def _about_missing_sentences(
        self, *, open_work: OpenWork
    ) -> Iterator[OwnerQuestion]:
        """
        :param open_work: All the open work.
        :return: What the owner learned from each piece they stopped without a word.
        """
        title_by_name = {task.work_name: task.plain_title for task in open_work.tasks}
        for verdict in self.knowledge.verdicts.works:
            if verdict.text is None:
                yield OwnerQuestion(
                    kind=QuestionKind.WHAT_LEARNED,
                    title=title_by_name.get(verdict.work_name, verdict.written_name),
                    work=verdict.work,
                )

    def _about_done_work(self) -> Iterator[OwnerQuestion]:
        """
        :return: Whether each piece the owner did is finished whose plan or issue still
            offers it after :attr:`days_until_done_is_asked`.
        """
        for task in self.tasks:
            done_on = self.knowledge.done_day_by_work_name.get(task.work_name)
            if (
                done_on is None
                or task.is_never_listed
                or isinstance(task.root_persistent_entity, ExtraWorkTask)
                or (self.benefit_order.day - done_on).days
                < self.days_until_done_is_asked
            ):
                continue
            yield OwnerQuestion(
                kind=QuestionKind.FINISHED,
                title=task.plain_title,
                work=task.work_reference,
                proof_text=f"You said on {FullDay(day=done_on).text} that you did it.",
            )

    def _about_ends(self, *, title_by_name: dict[str, str]) -> Iterator[OwnerQuestion]:
        """
        :param title_by_name: The title of each open piece of work.
        :return: Whether each piece is over that a likely end keeps off the day's list or
            the next, in that order; the answer about any other changes no list yet, so
            it is asked for once the piece comes up.
        """
        for work_name in (*self.held_off_names, *self.next_held_off_names):
            end = self.knowledge.aims.end_of(work_name=work_name)
            yield OwnerQuestion(
                kind=QuestionKind.FINISHED,
                title=title_by_name[work_name],
                work=self.knowledge.observations.work_by_name[work_name].work,
                proof_text=end.proof_text,
                proof_url=end.proof_url,
                is_landing_proven=end.is_landing,
                holds_off_entry=work_name in self.held_off_names,
            )

    def count_ends_not_asked(self, *, open_work: OpenWork) -> int:
        """
        :param open_work: All the open work.
        :return: How many other pieces have a likely end.
        """
        asked_names = {*self.held_off_names, *self.next_held_off_names}
        return sum(
            work_name not in asked_names
            and (end := self.knowledge.aims.end_of(work_name=work_name)) is not None
            and end.certainty is ObservationCertainty.LIKELY
            for work_name in {
                WorkReferenceText().caseless_name_of(reference=piece.work)
                for piece in open_work.pieces
            }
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
