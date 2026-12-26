"""
What the owner can answer about one task of their own day.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.questions_section import QuestionSubject
from basstler.plan_site.private_day.offered_answers import (
    AnyOfferedAnswer,
    OfferedFeedback,
    OfferedOption,
)
from basstler.plan_site.private_day.task_actions import (
    AnswerOption,
    QuestionToAnswer,
    QuietLabel,
    TaskAction,
)
from basstler.recommender.page_answers import QuestionKind, StillWantedOption
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    FeedbackAction,
    QuestionDocument,
    QuestionOption,
)
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_reference import WorkReference, WorkReferenceText

LINE_START_BY_OPTION: dict[StillWantedOption, str] = {
    StillWantedOption.KEEP: "Kept",
    StillWantedOption.DROP: "Off your list",
}
"""
How the line that takes a question's place begins.
"""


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

    title: str
    """
    What the page calls it.
    """

    full_title: str
    """
    What it is, in all its words.
    """

    action: TaskAction
    """
    How it is taken up.
    """

    @property
    def has_open_pull_request(self) -> bool:
        """
        Whether an open pull request with the work was seen.
        """
        task = self.facts.task_of(work=self.work)
        return task is not None and task.open_pull_request is not None

    @property
    def offered(self) -> tuple[AnyOfferedAnswer, ...]:
        """
        Each answer in the order of the buttons.
        """
        if isinstance(self.action, QuestionToAnswer):
            return (*self._options_of(question=self.action), self._later())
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
        line = f"{LINE_START_BY_OPTION[option.option]}: {self.title}"
        if option.option is StillWantedOption.DROP and self.has_open_pull_request:
            line = f"{line}. The pull request stays open."
        return OfferedOption(
            path=path,
            label=option.label,
            confirmation=line,
            option=option.option,
        )

    def _later(self) -> OfferedFeedback:
        """
        :return: Putting the task off.
        """
        days = CountedNoun(count=self.facts.snooze_days, singular="day").text
        return self._feedback(
            label=QuietLabel.LATER,
            action=FeedbackAction.NOT_NOW,
            line_start=f"Hidden for {days}",
        )

    def _done(self) -> OfferedFeedback:
        """
        :return: Saying that the task was done.
        """
        return self._feedback(
            label=QuietLabel.DONE,
            action=FeedbackAction.DONE,
            line_start="Done, off your list",
        )

    def _feedback(
        self, *, label: QuietLabel, action: FeedbackAction, line_start: str
    ) -> OfferedFeedback:
        """
        :param label: What the button reads.
        :param action: What it says of the task.
        :param line_start: How the line in place of the task begins.
        :return: The answer.
        """
        item = self.facts.entry_path_of(work=self.work).identifier
        return OfferedFeedback(
            path=PageDocumentPath(
                collection=PageCollection.FEEDBACK,
                identifier=f"{self.facts.day}--{item}--{action}",
            ),
            label=label,
            confirmation=f"{line_start}: {self.title}",
            item=item,
            day=self.facts.day,
            action=action,
        )
