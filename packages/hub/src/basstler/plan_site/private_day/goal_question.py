"""
The one question of a day that is about a goal and no task.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.questions_section import QuestionsSection
from basstler.plan_site.private_day.offered_answers import (
    CHOSEN_DAY,
    OfferedAnswer,
    OfferedOption,
    QuestionHeading,
)
from basstler.recommender.page_answers import (
    DecisionOption,
    GoalCannotBeMetOption,
    GoalPassedOption,
    QuestionKind,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    QuestionDocument,
    QuestionOption,
)
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.recommender.wording import BeginningOfText

QUESTION_CHOICES: dict[str, str] = {
    QuestionKind.DECISION: "Do it or drop it",
    QuestionKind.GOAL_PASSED: "New day, over or dropped",
    QuestionKind.GOAL_CANNOT_BE_MET: "Drop work or move the day",
}
"""
What there is to choose in each kind of question about a goal, which its title says.
"""

QUESTION_WORDS: dict[str, str] = {
    QuestionKind.DECISION: "Its work waits until you decide.",
    QuestionKind.GOAL_PASSED: "Its last day passed.",
    QuestionKind.GOAL_CANNOT_BE_MET: "It takes longer than you have.",
}
"""
Why each kind of question about a goal is asked, in few words.
"""

ANSWER_LABELS: dict[str, str] = {
    DecisionOption.YES: "Do it",
    DecisionOption.NO: "Drop it",
    DecisionOption.LATER: "Ask later",
    GoalPassedOption.NEW_DAY: "New day",
    GoalPassedOption.ENDED: "It is over",
    GoalPassedOption.DROPPED: "Drop it",
    GoalCannotBeMetOption.LEAVE_OUT: "Drop work",
    GoalCannotBeMetOption.OTHER_DAY: "Move day",
}
"""
What the button of each answer to one reads.
"""

NEW_DAY_LINE = f"The last day is now {CHOSEN_DAY}. The next Refresh uses it."
"""
What an answer that moves the last day does.
"""

ANSWER_LINES: dict[str, str] = {
    DecisionOption.YES: "Its work can come on your list from the next Refresh.",
    DecisionOption.NO: "Dropped. Its work stays off your list.",
    DecisionOption.LATER: "You are asked again in four weeks. Its work waits.",
    GoalPassedOption.NEW_DAY: NEW_DAY_LINE,
    GoalPassedOption.ENDED: (
        "Your words are kept. The goal is over from the next Refresh."
    ),
    GoalPassedOption.DROPPED: (
        "Dropped. Its work leaves your list with the next Refresh."
    ),
    GoalCannotBeMetOption.LEAVE_OUT: (
        "Your words are kept. No work left your list yet."
    ),
    GoalCannotBeMetOption.OTHER_DAY: NEW_DAY_LINE,
}
"""
What each answer does, and what it does not, said once it is stored.
"""

STOPPED_WORK_LINE = (
    "Your words are kept. The work leaves your list with the next Refresh."
)
"""
What stopping does where a single piece of work was aimed at, which it closes.
"""

ANSWER_REQUESTS: dict[str, str] = {
    GoalPassedOption.NEW_DAY: "The new last day",
    GoalPassedOption.ENDED: "What came out? One sentence.",
    GoalPassedOption.DROPPED: "Why? One sentence.",
    GoalCannotBeMetOption.LEAVE_OUT: "Which work? One sentence.",
    GoalCannotBeMetOption.OTHER_DAY: "The new last day",
}
"""
What an answer that needs more than its button asks for.
"""

LEARNED_REQUEST = "What did you learn? One sentence."
"""
What leaving out asks for where a single piece of work was aimed at.
"""

# %% what the page shows


class GoalQuestion(ValidatedJSONModel):
    """
    What the owner is asked about a goal.
    """

    title: str
    """
    The goal, in the words there is room for.
    """

    text: str
    """
    Why it is asked.
    """

    answers: tuple[OfferedOption, ...]
    """
    The answers to choose from.
    """

    choice: str = ""
    """
    What there is to choose, empty in a day kept before questions said it.
    """

    @property
    def heading(self) -> str:
        """
        The question, which can be read alone.
        """
        if not self.choice:
            return self.title
        return QuestionHeading(choice=self.choice, subject=self.title).text


# %% making it


@dataclass(frozen=True, kw_only=True)
class GoalQuestionMaker:
    """
    Picks the day's question about a goal and says it in few words.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    limits: FoldedTaskLimits = field(default_factory=FoldedTaskLimits)
    """
    How many words it shows, as a task does.
    """

    @cached_property
    def asked(self) -> tuple[PageDocumentPath, QuestionDocument] | None:
        """
        The question with its document, ``None`` on a day without one.
        """
        section = QuestionsSection(
            facts=self.facts, most_a_day=1, kinds=frozenset(QUESTION_WORDS)
        )
        return next(section.made_documents(), None)

    @property
    def question(self) -> GoalQuestion | None:
        """
        It as the page shows it.
        """
        if self.asked is None:
            return None
        path, document = self.asked
        text = QUESTION_WORDS[document.kind]
        choice = QUESTION_CHOICES[document.kind]
        labels = [ANSWER_LABELS[option.key] for option in document.options]
        room = self.limits.most_words - len(" ".join((text, choice, *labels)).split())
        asked = GoalQuestion(
            title=BeginningOfText(words=document.title, most_words=room).text,
            text=text,
            answers=(),
            choice=choice,
        )
        answer_path = PageDocumentPath(
            collection=PageCollection.QUESTION_ANSWERS, identifier=path.identifier
        )
        return replace(
            asked,
            answers=tuple(
                OfferedOption(
                    path=answer_path,
                    label=ANSWER_LABELS[option.key],
                    confirmation=OfferedAnswer.line_about(
                        title=asked.heading,
                        outcome=self._outcome_of(document=document, option=option),
                    ),
                    option=option.key,
                    explanation=self._request_of(document=document, option=option),
                    needs=option.needs,
                )
                for option in document.options
            ),
        )

    @staticmethod
    def _outcome_of(*, document: QuestionDocument, option: QuestionOption) -> str:
        """
        :param document: The question.
        :param option: One answer to it.
        :return: What that answer does.
        """
        if document.work is not None and option.needs is AnswerNeed.SENTENCE:
            return STOPPED_WORK_LINE
        return ANSWER_LINES[option.key]

    @staticmethod
    def _request_of(*, document: QuestionDocument, option: QuestionOption) -> str:
        """
        :param document: The question.
        :param option: One answer to it.
        :return: What it asks for, else what it means in more words.
        """
        if document.work is not None and option.key == GoalCannotBeMetOption.LEAVE_OUT:
            return LEARNED_REQUEST
        return ANSWER_REQUESTS.get(option.key, option.text)
