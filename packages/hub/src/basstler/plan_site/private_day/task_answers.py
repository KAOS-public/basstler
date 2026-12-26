"""
What the owner can answer about one task of their own day.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import timedelta
from functools import cached_property

from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.questions_section import QuestionSubject
from basstler.plan_site.private_day.offered_answers import (
    AnyOfferedAnswer,
    OfferedAnswer,
    OfferedFeedback,
    OfferedOption,
)
from basstler.plan_site.private_day.task_actions import (
    AnswerOption,
    QuestionToAnswer,
    QuietLabel,
    TaskAction,
)
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.day_plan import DayPlanner
from basstler.recommender.owner_settings import ShareCounts, ShareCountsSetting
from basstler.recommender.page_answers import QuestionKind, StillWantedOption
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackAction,
    QuestionDocument,
    QuestionOption,
)
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_reference import WorkReference, WorkReferenceText


@dataclass(frozen=True, kw_only=True)
class TaskAnswers:
    """
    The answers one task offers, each with its document.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    work: WorkReference
    """
    The task's work.
    """

    heading: str
    """
    What the page calls it, or asks about it.
    """

    full_title: str
    """
    What it is, in all its words.
    """

    action: TaskAction
    """
    How it is taken up.
    """

    @cached_property
    def assessed(self) -> AssessedTask | None:
        """
        What is known of it, ``None`` for what fills a list that would be empty.
        """
        return self.facts.task_of(work=self.work)

    @property
    def offered(self) -> tuple[AnyOfferedAnswer, ...]:
        """
        Each answer in the order of the buttons.
        """
        if isinstance(self.action, QuestionToAnswer):
            return (*self._options_of(question=self.action), self._later())
        if self.assessed is not None and self.assessed.has_visible_end:
            return (self._later(),)
        return (self._later(), self._done())

    @property
    def question_path(self) -> PageDocumentPath:
        """
        The document asking whether the work is still wanted.
        """
        return QuestionSubject(
            kind=QuestionKind.STILL_WANTED,
            name=WorkReferenceText().caseless_name_of(reference=self.work),
            about_day=None,
        ).path_on(day=self.facts.day)

    def question_document(self, *, question: QuestionToAnswer) -> QuestionDocument:
        """
        :param question: The task's question.
        :return: What :attr:`question_path` holds.
        """
        return QuestionDocument(
            day=self.facts.day,
            order=1,
            kind=QuestionKind.STILL_WANTED,
            title=self.full_title,
            text="Do you still want this?",
            options=tuple(
                QuestionOption(key=option.option, text=option.label)
                for option in question.options
            ),
            work=self.work,
            asked_on=self.facts.day,
        )

    def _options_of(self, *, question: QuestionToAnswer) -> Iterator[OfferedOption]:
        """
        :param question: The task's question.
        :return: Each answer to it.
        """
        path = PageDocumentPath(
            collection=PageCollection.QUESTION_ANSWERS,
            identifier=self.question_path.identifier,
        )
        for option in question.options:
            yield self._option_of(path=path, option=option)

    def _option_of(
        self, *, path: PageDocumentPath, option: AnswerOption
    ) -> OfferedOption:
        """
        :param path: The document of the question's answer.
        :param option: One option.
        :return: The answer choosing it.
        """
        return OfferedOption(
            path=path,
            label=option.label,
            confirmation=OfferedAnswer.line_about(
                title=self.heading,
                outcome=(
                    self._outcome_of_dropping
                    if option.option is StillWantedOption.DROP
                    else self._outcome_of_keeping
                ),
            ),
            option=option.option,
        )

    @property
    def _outcome_of_keeping(self) -> str:
        """
        What the page does once the owner still wants it, whose use nobody knows yet.
        """
        weeks = CountedNoun(
            count=DayPlanner.time_until_asked_again // timedelta(weeks=1),
            singular="week",
        )
        return (
            "Kept, but off your list until somebody says whom it helps. You are not "
            f"asked again for {weeks.text}."
        )

    @property
    def _outcome_of_dropping(self) -> str:
        """
        What the page does once the owner wants it no more, and what it leaves alone.
        """
        dropped = "Dropped from your list."
        if self.assessed is None or self.assessed.open_pull_request is None:
            return dropped
        number = self.assessed.open_pull_request.number
        return f"{dropped} #{number} stays open on GitHub."

    @property
    def _outcome_of_finishing(self) -> str:
        """
        What the page does once the owner did it, and what it counts, points only where
        their setting counts such work.
        """
        setting = self.facts.knowledge.settings.in_effect(kind=ShareCountsSetting)
        if setting.value is ShareCounts.LANDED_WORK:
            return "Off your list. No points: you count merged work alone."
        points_by_area = {} if self.assessed is None else self.assessed.points_by_area
        if not points_by_area:
            return "Off your list. It counts for no area."
        points = CountedNoun(count=self.assessed.points_for_each_area, singular="point")
        counts = "counts" if points.count == 1 else "count"
        areas = " and ".join(
            f"for your {self.facts.areas.word_of(area_name=area_name)}"
            for area_name in points_by_area
        )
        return f"Off your list. {points.text} {counts} {areas} from the next Refresh."

    def _later(self) -> OfferedFeedback:
        """
        :return: Putting the task off.
        """
        days = CountedNoun(count=self.facts.snooze_days, singular="day").text
        return self._feedback(
            label=QuietLabel.LATER,
            action=FeedbackAction.NOT_NOW,
            outcome=f"Hidden for {days}.",
        )

    def _done(self) -> OfferedFeedback:
        """
        :return: Saying that the task was done.
        """
        return replace(
            self._feedback(
                label=QuietLabel.DONE,
                action=FeedbackAction.DONE,
                outcome=self._outcome_of_finishing,
            ),
            explanation="What came of it? A link or one sentence.",
            needs=AnswerNeed.SENTENCE,
        )

    def _feedback(
        self, *, label: QuietLabel, action: FeedbackAction, outcome: str
    ) -> OfferedFeedback:
        """
        :param label: What the button reads.
        :param action: What it says of the task.
        :param outcome: What it does, in sentences.
        :return: The answer.
        """
        item = self.facts.entry_path_of(work=self.work).identifier
        return OfferedFeedback(
            path=PageDocumentPath(
                collection=PageCollection.FEEDBACK,
                identifier=f"{self.facts.day}--{item}--{action}",
            ),
            label=label,
            confirmation=OfferedAnswer.line_about(title=self.heading, outcome=outcome),
            item=item,
            day=self.facts.day,
            action=action,
        )
