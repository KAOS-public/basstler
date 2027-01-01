"""
The one question of a day that no task asks: about a goal, or about what work put off
waits for.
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
    WaitsForOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    QuestionDocument,
    QuestionOption,
)
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.recommender.wording import BeginningOfText, QuotedWords
from basstler.recommender.work_reference import WorkReferenceText

QUESTION_CHOICES: dict[str, str] = {
    QuestionKind.DECISION: "Do it or drop it",
    QuestionKind.GOAL_PASSED: "New day, over or dropped",
    QuestionKind.GOAL_CANNOT_BE_MET: "Drop work or move the day",
    QuestionKind.WAITS_FOR: "What it waits for",
}
"""
What there is to choose in each kind of question, which its title says.
"""

QUESTION_WORDS: dict[str, str] = {
    QuestionKind.DECISION: "Its work waits until you decide.",
    QuestionKind.GOAL_PASSED: "Its last day passed.",
    QuestionKind.GOAL_CANNOT_BE_MET: "It takes longer than you have.",
    QuestionKind.WAITS_FOR: "No open work fits. Is it done?",
}
"""
Why each kind of question is asked, in few words.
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


@dataclass(frozen=True, kw_only=True)
class AnswerWords:
    """
    What the page says of one answer.
    """

    label: str
    """
    What its button reads.
    """

    outcome: str
    """
    What it does, said once it is stored.
    """

    request: str
    """
    What it asks for, else what it means in more words.
    """


WAITS_FOR_WORDS: dict[str, AnswerWords] = {
    WaitsForOption.YES: AnswerWords(
        label="Yes",
        outcome="It comes back once that is done.",
        request="That work can come on your list, as this one waits for it.",
    ),
    WaitsForOption.ANOTHER: AnswerWords(
        label="Other work",
        outcome="You are asked whether the right work was found.",
        request="Which work? One sentence.",
    ),
    WaitsForOption.DAY: AnswerWords(
        label="On a day",
        outcome=f"It stays off your list until {CHOSEN_DAY}.",
        request="The day it comes back",
    ),
    WaitsForOption.LATER: AnswerWords(
        label="Not yet",
        outcome="It stays off your list. You are asked again in four weeks.",
        request="It stays off your list.",
    ),
}
"""
What is said of each answer to what work put off waits for.
"""

BACK_NOW_WORDS = AnswerWords(
    label="Yes",
    outcome="It can come on your list from the next Refresh.",
    request="Bring it back.",
)
"""
What is said of a yes where only the owner can tell that the time has come.
"""

LEARNED_REQUEST = "What did you learn? One sentence."
"""
What leaving out asks for where a single piece of work was aimed at.
"""

# %% what the page shows


class GoalQuestion(ValidatedJSONModel):
    """
    What the owner is asked about a goal or about work they put off.
    """

    title: str
    """
    The goal or the work, in the words there is room for.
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
    Picks the day's question that no task asks and says it in few words.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    limits: FoldedTaskLimits = field(default_factory=FoldedTaskLimits)
    """
    How many words it shows, as a task does.
    """

    most_proposed_words: int = 6
    """
    How many words of the work it proposes are shown.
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
        text = self._text_of(document=document)
        choice = QUESTION_CHOICES[document.kind]
        words_by_option = {
            option.key: self._words_of(document=document, option=option)
            for option in document.options
        }
        labels = [words.label for words in words_by_option.values()]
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
                    label=words_by_option[option.key].label,
                    confirmation=OfferedAnswer.line_about(
                        title=asked.heading,
                        outcome=words_by_option[option.key].outcome,
                    ),
                    option=option.key,
                    explanation=words_by_option[option.key].request,
                    needs=option.needs,
                )
                for option in document.options
            ),
        )

    def _text_of(self, *, document: QuestionDocument) -> str:
        """
        :param document: The question.
        :return: Why it is asked, with the work proposed where it asks about that.
        """
        condition = document.returns_after
        if condition is None or condition.work is None:
            return QUESTION_WORDS[document.kind]
        known = self.facts.task_of(work=condition.work)
        name = WorkReferenceText().caseless_name_of(reference=condition.work)
        title = (
            self.facts.knowledge.title_by_work_name.get(name, name)
            if known is None
            else known.plain_title
        )
        proposed = QuotedWords(words=title, most_words=self.most_proposed_words)
        return f"Do you mean {proposed.text}?"

    def _words_of(
        self, *, document: QuestionDocument, option: QuestionOption
    ) -> AnswerWords:
        """
        :param document: The question.
        :param option: One answer to it.
        :return: What the page says of that answer.
        """
        condition = document.returns_after
        if document.kind == QuestionKind.WAITS_FOR:
            is_told_by_owner = condition is None or condition.work is None
            if option.key == WaitsForOption.YES and is_told_by_owner:
                return BACK_NOW_WORDS
            return WAITS_FOR_WORDS[option.key]
        is_stopping_work = document.work is not None
        return AnswerWords(
            label=ANSWER_LABELS[option.key],
            outcome=(
                STOPPED_WORK_LINE
                if is_stopping_work and option.needs is AnswerNeed.SENTENCE
                else ANSWER_LINES[option.key]
            ),
            request=(
                LEARNED_REQUEST
                if is_stopping_work and option.key == GoalCannotBeMetOption.LEAVE_OUT
                else ANSWER_REQUESTS.get(option.key, option.text)
            ),
        )
