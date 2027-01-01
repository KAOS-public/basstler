"""
The owner's own day and everything else they could do, in the order of what helps them.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from typing import Self

from pydantic import AwareDatetime

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import DailyListEntry
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.plan_site.exceptions import ListedWorkUnknown
from basstler.plan_site.private_day.goal_question import (
    GoalQuestion,
    GoalQuestionMaker,
)
from basstler.plan_site.private_day.list_reasons import (
    ListReasons,
    ListReasonsMaker,
)
from basstler.plan_site.private_day.offered_answers import (
    AnyOfferedAnswer,
    OfferedAnswer,
)
from basstler.plan_site.private_day.private_task import PrivateTask, PrivateTaskMaker
from basstler.recommender.day_plan import ListingReason
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.page_words import WORDS_BY_NO_ANSWER_REASON
from basstler.recommender.priority_policy import WeeklyTarget
from basstler.recommender.short_texts import FoldedTaskLimits, ShortTexts
from basstler.recommender.wording import CountedNoun, PlainDay, SentenceStart
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

# %% what the page shows


class AreaTasks(ValidatedJSONModel):
    """
    The ready tasks of one area.
    """

    area_word: str
    """
    What the page calls the area.
    """

    tasks: tuple[PrivateTask, ...]
    """
    The tasks, the one that helps most first.
    """


class UnjudgedWork(ValidatedJSONModel):
    """
    Ready work of which nobody said whom it helps.
    """

    title: str
    """
    What it is.
    """

    url: str | None
    """
    The first page that shows it, ``None`` when none does.
    """

    @classmethod
    def of_work(cls, *, work: WorkReference, links: WorkLinks) -> Self:
        """
        :param work: A piece of work.
        :param links: The links of the morning's work.
        :return: It with the first of its links, under that link's own title.
        """
        link = next(iter(links.links_of(work=work)), None)
        if link is None:
            return cls(title=links.title_of(work=work), url=None)
        return cls(title=link.title, url=link.url)


class PrivateDay(ValidatedJSONModel):
    """
    What the owner could do today by their private inputs, unlike
    :class:`~basstler.plan_site.recommendations.Recommendations`, which every reader of
    a site sees.
    """

    day: date
    """
    The day.
    """

    ranked_at: AwareDatetime
    """
    When the plans were last read.
    """

    today: tuple[PrivateTask, ...]
    """
    The tasks of the day, in the order to take them.
    """

    points: int
    """
    What the tasks of the day take together, questions left out.
    """

    done_points: float
    """
    What was done on the day already.
    """

    most_points: int
    """
    What a day may hold.
    """

    other_tasks: tuple[AreaTasks, ...]
    """
    Every other task that is ready and known to be of use, the area the policy gives the
    largest least share first.
    """

    unjudged: tuple[UnjudgedWork, ...]
    """
    The ready work nobody judged.
    """

    are_answers_kept: bool
    """
    Whether anything keeps what the owner answers, so that the page may ask.
    """

    snooze_days: int
    """
    For how many days a task is put off.
    """

    goal_question: GoalQuestion | None = None
    """
    What is asked that no task asks, ``None`` for nothing or where no answer is kept.
    """

    list_reasons: ListReasons | None = None
    """
    Why the list is as it is, ``None`` where no answer is kept.
    """

    answered_earlier: tuple[tuple[AnyOfferedAnswer, ...], ...] = ()
    """
    The answers that an earlier page of the same day offered and this one does not,
    those about one thing together, one of them given.
    """

    free_place_text: str | None = None
    """
    Why nothing took the place of a task that was answered, ``None`` where something did
    or none was.
    """

    new_work_text: str | None = None
    """
    That new work was not judged on the day and why, ``None`` where all of it was.
    """

    @property
    def day_text(self) -> str:
        """
        The day as a reader names it.
        """
        return PlainDay(named_day=self.day, day=self.day).text

    @property
    def tasks(self) -> tuple[PrivateTask, ...]:
        """
        Every task, those of the day first.
        """
        return (
            *self.today,
            *(task for area in self.other_tasks for task in area.tasks),
        )

    @property
    def answer_groups(self) -> Iterator[tuple[OfferedAnswer, ...]]:
        """
        The answers that can be given or taken back, those about one thing together.
        """
        for task in self.tasks:
            yield task.answers
        if self.goal_question is not None:
            yield self.goal_question.answers
        if self.list_reasons is not None:
            yield from self.list_reasons.answer_groups
        yield from self.answered_earlier

    def work_answered_by(self, *, answer: OfferedAnswer) -> str | None:
        """
        :param answer: An answer.
        :return: The work of the day's task it is about, as a private file names it,
            ``None`` when it is about something else.
        """
        return next(
            (task.written_name for task in self.tasks if answer in task.answers), None
        )

    def following(self, *, answered: Iterable[tuple[OfferedAnswer, ...]]) -> Self:
        """
        :param answered: The answers an earlier page of the same day offered about each
            thing that was answered.
        :return: The day, with those of them it does not offer itself.
        """
        offered = {
            answer.identifier for group in self.answer_groups for answer in group
        }
        left_over = (
            tuple(answer for answer in group if answer.identifier not in offered)
            for group in answered
        )
        return replace(self, answered_earlier=tuple(filter(None, left_over)))

    @property
    def reason_for_free_place(self) -> str:
        """
        Why nothing comes in where the list has a free place.
        """
        if not self.other_task_count:
            return "Nothing takes the free place: no other useful task is ready."
        if self.points + self.done_points >= self.most_points:
            return "Nothing takes the free place: the day's points are used up."
        return "Nothing takes the free place: no other task fits what is left."

    @property
    def other_task_count(self) -> int:
        """
        How many :attr:`other_tasks` there are.
        """
        return sum(len(area.tasks) for area in self.other_tasks)


# %% making it


@dataclass(frozen=True, kw_only=True)
class PrivateDayMaker:
    """
    Puts the day's list and the other ready work on one page.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    benefit_order: BenefitOrder
    """
    The order of what helps the owner.
    """

    limits: FoldedTaskLimits = field(default_factory=FoldedTaskLimits)
    """
    How many words a task shows.
    """

    short_texts: ShortTexts = field(default_factory=ShortTexts)
    """
    What was written in few words, the rules' own words where nothing was.
    """

    are_answers_kept: bool = False
    """
    Whether anything keeps what the owner answers.
    """

    @property
    def private_day(self) -> PrivateDay:
        """
        The day.

        :raises ListedWorkUnknown: If the list holds work the other files do not.
        """
        entries = [
            (entry, self._task_of(entry=entry))
            for entry in self.facts.daily_list.entries
        ]
        listed_names = {task.work_name for _, task in entries}
        others = [
            task
            for task in self.benefit_order.arrange(tasks=self.facts.tasks)
            if task.is_listable and task.work_name not in listed_names
        ]
        links = WorkLinks(facts=self.facts)
        return PrivateDay(
            day=self.facts.day,
            ranked_at=self.facts.ranked_at,
            today=tuple(
                self._listed(entry=entry, task=task) for entry, task in entries
            ),
            points=self.facts.daily_list.account.listed_points,
            done_points=self.facts.daily_list.account.done_points,
            most_points=(
                self.facts.settled_policy.daily_queue.maximum_point_budget_for_the_day
            ),
            other_tasks=self._by_area(
                tasks=[task for task in others if task.is_worth_listing]
            ),
            unjudged=tuple(
                UnjudgedWork.of_work(work=task.work_reference, links=links)
                for task in others
                if task.is_usefulness_open
            ),
            are_answers_kept=self.are_answers_kept,
            snooze_days=self.facts.snooze_days,
            goal_question=(
                self.goal_question_maker.question if self.are_answers_kept else None
            ),
            list_reasons=(
                ListReasonsMaker(
                    facts=self.facts, task_maker=self.task_maker
                ).list_reasons
                if self.are_answers_kept
                else None
            ),
            new_work_text=self._new_work_text,
        )

    @property
    def _new_work_text(self) -> str | None:
        """
        What :attr:`PrivateDay.new_work_text` says.
        """
        knowledge = self.facts.knowledge
        causes = [
            cause
            for work_name, cause in knowledge.session_judgements.causes_on(
                day=self.facts.day
            ).items()
            if not knowledge.is_judged(work_name=work_name)
        ]
        if not causes:
            return None
        *_, last = causes
        said = "" if last.said is None else f" ({last.said})"
        return (
            f"{CountedNoun(count=len(causes), singular='piece').text} of new work not "
            f"judged today: {WORDS_BY_NO_ANSWER_REASON[last.reason]}{said}."
        )

    @cached_property
    def goal_question_maker(self) -> GoalQuestionMaker:
        """
        What picks the question that no task asks.
        """
        return GoalQuestionMaker(facts=self.facts, limits=self.limits)

    @cached_property
    def task_maker(self) -> PrivateTaskMaker:
        """
        What says each task in few words.
        """
        return PrivateTaskMaker(
            facts=self.facts,
            limits=self.limits,
            short_texts=self.short_texts,
            are_answers_kept=self.are_answers_kept,
            weights=self.benefit_order.weights,
        )

    def _task_of(self, *, entry: DailyListEntry) -> AssessedTask:
        """
        :param entry: An entry of the day's list.
        :raises ListedWorkUnknown: If neither the ranking nor a private file has it.
        :return: What is known of its work.
        """
        known = self.facts.task_of(work=entry.work)
        if known is not None:
            return known
        for last_resort in self.facts.last_resorts:
            if last_resort.work_reference == entry.work:
                return last_resort
        raise ListedWorkUnknown(work_name=WorkReferenceText().write(owned=entry.work))

    def _listed(self, *, entry: DailyListEntry, task: AssessedTask) -> PrivateTask:
        """
        :param entry: An entry of the day's list.
        :param task: What is known of its work.
        :return: The entry as the page shows it.
        """
        return self.task_maker.task_from(
            task=task,
            is_question=entry.question is not None,
            goal=entry.goal,
            keeps_goal_moving=entry.listed_because is ListingReason.NEXT_GOAL,
        )

    def _by_area(self, *, tasks: list[AssessedTask]) -> tuple[AreaTasks, ...]:
        """
        :param tasks: Tasks, the one that helps most first.
        :return: The tasks of each area, in the order of :meth:`_area_order`.
        """
        by_area: defaultdict[str | None, list[AssessedTask]] = defaultdict(list)
        for task in tasks:
            by_area[task.focus_area_name].append(task)
        return tuple(
            AreaTasks(
                area_word=SentenceStart(
                    words=self.facts.areas.word_of(area_name=area_name)
                ).text,
                tasks=tuple(
                    self.task_maker.task_from(task=task) for task in by_area[area_name]
                ),
            )
            for area_name in self._area_order
            if area_name in by_area
        )

    @property
    def _area_order(self) -> list[str | None]:
        """
        The areas, the largest least share leading, then those without a share as the
        policy lists them, those with only a most share and at last none.
        """
        policy = self.facts.settled_policy
        targets = {target.focus_area_name: target for target in policy.weekly_targets}

        return [
            *sorted(
                policy.focus_area_names,
                key=lambda area_name: self._place_of(target=targets.get(area_name)),
            ),
            None,
        ]

    @staticmethod
    def _place_of(*, target: WeeklyTarget | None) -> tuple[float, bool]:
        """
        :param target: How much of a week an area gets, ``None`` where nothing says.
        :return: What the areas are sorted by, the smallest leading.
        """
        if target is None:
            return (0.0, False)
        least_share = target.least_point_share_of_the_week or 0.0
        return (-least_share, least_share == 0.0)
