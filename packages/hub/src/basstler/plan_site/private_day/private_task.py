"""
One task of the owner's own day, short enough to take in at once.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Annotated

from basstler.github.repository import PullRequestReference, Repository
from basstler.github.wire_form import PullRequestAddress
from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.daily_list import ListedGoal
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.plan_site.private_day.offered_answers import (
    AnyOfferedAnswer,
    QuestionHeading,
)
from basstler.plan_site.private_day.state_chip import StateChip, TaskState
from basstler.plan_site.private_day.task_actions import (
    AnyTaskAction,
    PageToOpen,
    QuietLabel,
    TaskAtHand,
)
from basstler.plan_site.private_day.task_answers import TaskAnswers
from basstler.plan_site.review_command import PullRequestReview
from basstler.recommender.assessed_task import AssessedTask, UsefulWaitingWork
from basstler.recommender.benefit_order import BenefitOrder, BenefitWeights
from basstler.recommender.new_ideas import BENEFICIARY_WORDS
from basstler.recommender.page_documents import LinkKind
from basstler.recommender.page_words import PLAIN_SIZES
from basstler.recommender.private_inputs import BenefitSize
from basstler.recommender.short_texts import FoldedTaskLimits, ShortTexts
from basstler.recommender.wording import BeginningOfText, CountedNoun, QuotedWords
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    IssueReference,
    WorkNamedInFile,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind

NOBODY_KNOWS = "Nobody knows yet whom it helps."
"""
Why a task is shown that was never judged, and why one is asked about.
"""

# %% the task


class PrivateTask(ValidatedJSONModel):
    """
    A task as the owner's own hub page shows it.
    """

    work: WorkNamedInFile
    """
    The work.
    """

    title: str
    """
    What it is, in the few words there is room for.
    """

    full_title: str
    """
    What it is, in all its words.
    """

    task_kind: TaskKind
    """
    What the owner does.
    """

    size_text: str
    """
    The time or else the points it takes, empty for a question.
    """

    points_text: str
    """
    The points it takes of the day, empty for a question, which takes none.
    """

    state: StateChip
    """
    How it stands.
    """

    reason: str
    """
    Why it is worth doing.
    """

    action: AnyTaskAction
    """
    How it is taken up.
    """

    is_question: bool = False
    """
    Whether it only asks if the work is still wanted.
    """

    answers: tuple[AnyOfferedAnswer, ...] = ()
    """
    What can be answered about it, those of a question first; nothing where no answer is
    kept.
    """

    review_pull_request: Annotated[
        PullRequestReference | None, PullRequestAddress()
    ] = None
    """
    The open pull request with the work, ``None`` without one.
    """

    @property
    def review(self) -> PullRequestReview | None:
        """
        The review of :attr:`review_pull_request`, ``None`` without one.
        """
        if self.review_pull_request is None:
            return None
        return PullRequestReview(pull_request=self.review_pull_request)

    @property
    def written_name(self) -> str:
        """
        The work as a private file names it.
        """
        return WorkReferenceText().write(owned=self.work)

    @property
    def heading(self) -> str:
        """
        :attr:`title`, or the question about it, which can be read alone.
        """
        if not self.is_question:
            return self.title
        return QuestionHeading(choice="Keep or drop", subject=self.title).text

    @property
    def kind_text(self) -> str:
        """
        What the owner does, empty for building, which most tasks are; a question is a
        decision, whatever the work is.
        """
        if self.task_kind is TaskKind.BUILD:
            return ""
        shown_kind = TaskKind.DECIDE if self.is_question else self.task_kind
        return shown_kind.capitalize()

    @property
    def word_count_beside_title(self) -> int:
        """
        How many words it shows besides :attr:`title`, every button there can be
        included and the points beside a time left out.
        """
        texts = (
            self.kind_text,
            self.size_text,
            self.state.text,
            self.reason,
            *self.action.button_labels,
            *QuietLabel,
            *((PullRequestReview.label,) if self.review_pull_request else ()),
        )
        words_around_title = len(self.heading.split()) - len(self.title.split())
        return words_around_title + sum(len(text.split()) for text in texts)


# %% making one


@dataclass(frozen=True, kw_only=True)
class PrivateTaskMaker:
    """
    Says everything one morning knows of a task in few words.
    """

    facts: PageFacts
    """
    What the morning knows.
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

    weights: BenefitWeights = field(default_factory=BenefitWeights)
    """
    What each benefit counts for the owner.
    """

    @cached_property
    def _benefit_order(self) -> BenefitOrder:
        """
        The order of what helps the owner on the day.
        """
        return BenefitOrder(day=self.facts.day, weights=self.weights)

    def task_from(
        self,
        *,
        task: AssessedTask,
        is_question: bool = False,
        goal: ListedGoal | None = None,
        keeps_goal_moving: bool = False,
    ) -> PrivateTask:
        """
        :param task: What is known of a task.
        :param is_question: Whether the owner is only asked if it is still wanted.
        :param goal: How what it is a step of stands, ``None`` without any.
        :param keeps_goal_moving: Whether it has the place kept for that goal.
        :return: The task as the page shows it.
        """
        links = WorkLinks(facts=self.facts)
        at_hand = TaskAtHand(
            task=task,
            is_question=is_question,
            links=links.links_of(work=task.work_reference),
            repository=self._repository_of(task=task),
        )
        action = at_hand.action_where(are_answers_kept=self.are_answers_kept)
        state = TaskState(
            at_hand=at_hand,
            day=self.facts.day,
            seen_by_url=links.seen_by_url,
            goal=goal,
        ).chip
        review_pull_request = self._open_pull_request_of(at_hand=at_hand)
        if isinstance(action, PageToOpen) and review_pull_request is not None:
            action = action.beside_review(
                pull_request=review_pull_request, chip_url=state.url
            )
        written = self.short_texts.text_for(task=task)
        title = task.plain_title if written is None else written.title
        reason = self._reason_of(task=task) if written is None else written.reason
        if keeps_goal_moving and goal is not None:
            reason = self._moving_reason_of(goal=goal)
        freed = self._benefit_order.most_useful_freed_by(task=task)
        if freed is not None:
            reason = self._waiting_reason_of(freed=freed)
        if task.priority_issue is not None:
            reason = task.priority_issue.reason
        if is_question:
            reason = NOBODY_KNOWS
        points = CountedNoun(count=task.ledger_points, singular="point").text
        shown = PrivateTask(
            work=task.work_reference,
            title=title,
            full_title=task.plain_title,
            task_kind=TaskKind.ANSWER if is_question else task.task_kind,
            size_text="" if is_question else self._time_text_of(task=task) or points,
            points_text="" if is_question else points,
            state=state,
            reason=reason,
            action=action,
            is_question=is_question,
            review_pull_request=review_pull_request,
        )
        room = self.limits.most_words - shown.word_count_beside_title
        named = replace(shown, title=BeginningOfText(words=title, most_words=room).text)
        if not self.are_answers_kept:
            return named
        return replace(named, answers=self.answers_of(task=named).offered)

    def answers_of(self, *, task: PrivateTask) -> TaskAnswers:
        """
        :param task: A task as the page shows it.
        :return: What the owner can answer about it.
        """
        return TaskAnswers(
            facts=self.facts,
            work=task.work,
            heading=task.heading,
            full_title=task.full_title,
            action=task.action,
        )

    def _open_pull_request_of(
        self, *, at_hand: TaskAtHand
    ) -> PullRequestReference | None:
        """
        :param at_hand: A task.
        :return: The open pull request with its work: the one read, else the one the
            ranking names that was not since read as over.
        """
        task = at_hand.task
        if task.open_pull_request is not None:
            return task.open_pull_request.reference
        ranked_url = task.root_persistent_entity.pull_request_url
        linked_urls = (
            link.url for link in at_hand.links if link.kind is LinkKind.PULL_REQUEST
        )
        seen_by_url = WorkLinks(facts=self.facts).seen_by_url
        for url in (ranked_url, *linked_urls):
            if url is None:
                continue
            seen = seen_by_url.get(url.lower())
            if seen is not None and seen.is_open:
                return seen.reference
            if seen is None and url == ranked_url:
                return PullRequestReference.from_url(url=url)
        return None

    def _repository_of(self, *, task: AssessedTask) -> Repository | None:
        """
        :param task: A task.
        :return: The repository it belongs to: its own, else the one its page is in.
        """
        own_repository = self._named_repository_of(work=task.work_reference)
        if own_repository is not None or task.start.url is None:
            return own_repository
        address = f"{task.start.url}/"
        return next(
            (
                repository
                for other in self.facts.tasks
                if (repository := self._named_repository_of(work=other.work_reference))
                and f"/{repository.full_name}/" in address
            ),
            None,
        )

    @staticmethod
    def _named_repository_of(*, work: WorkReference) -> Repository | None:
        """
        :param work: A piece of work.
        :return: The repository its name begins with, ``None`` when it has none.
        """
        match work:
            case ItemReference():
                return work.notes_repository
            case IssueReference():
                return work.repository
            case ExtraWorkReference():
                return None

    @staticmethod
    def _time_text_of(*, task: AssessedTask) -> str:
        """
        :param task: A task.
        :return: The time it takes, empty when nobody says.
        """
        if task.minutes is None:
            return ""
        hours, minutes_over = divmod(task.minutes, 60)
        if minutes_over:
            return f"{task.minutes} min"
        return CountedNoun(count=hours, singular="hour").text

    def _moving_reason_of(self, *, goal: ListedGoal) -> str:
        """
        :param goal: How a goal stands.
        :return: That a task keeps it moving, as short as a reason has to be.
        """
        opening, ending = "Keeps", "moving."
        room = self.limits.most_reason_words - len((opening, ending))
        name = QuotedWords(words=goal.name, most_words=room)
        return f"{opening} {name.text} {ending}"

    def _waiting_reason_of(self, *, freed: UsefulWaitingWork) -> str:
        """
        :param freed: What can go on once a task is done.
        :return: That it waits for the task, as short as a reason has to be.
        """
        waiting_words = "waits for it."
        room = self.limits.most_reason_words - len(waiting_words.split())
        title = QuotedWords(words=freed.title, most_words=room)
        return f"{title.text} {waiting_words}"

    @staticmethod
    def _reason_of(*, task: AssessedTask) -> str:
        """
        :param task: A task.
        :return: Why it is worth doing: whom it helps most.
        """
        sizes = tuple(BenefitSize)
        most_helped = min(
            (
                benefit
                for benefit in task.benefits
                if benefit.size is not BenefitSize.NONE
            ),
            key=lambda benefit: sizes.index(benefit.size),
            default=None,
        )
        if most_helped is None:
            return NOBODY_KNOWS
        return (
            f"Helps {BENEFICIARY_WORDS[most_helped.beneficiary]} "
            f"{PLAIN_SIZES[most_helped.size]}."
        )
