"""
The one question of a day that is about a goal and no task.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.questions_section import QuestionsSection
from basstler.plan_site.private_day.offered_answers import OfferedOption
from basstler.recommender.page_answers import (
    DecisionOption,
    GoalCannotBeMetOption,
    GoalPassedOption,
    QuestionKind,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import QuestionDocument
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.recommender.wording import BeginningOfText

QUESTION_WORDS: dict[str, str] = {
    QuestionKind.DECISION: "Do you go after it?",
    QuestionKind.GOAL_PASSED: "Its last day passed. What now?",
    QuestionKind.GOAL_CANNOT_BE_MET: "It takes longer than you have. What gives way?",
}
"""
What each kind of question about a goal asks, in few words.
"""

ANSWER_LABELS: dict[str, str] = {
    DecisionOption.YES: "Yes",
    DecisionOption.NO: "No, drop it",
    DecisionOption.LATER: "Ask in four weeks",
    GoalPassedOption.NEW_DAY: "New day",
    GoalPassedOption.ENDED: "It is over",
    GoalPassedOption.DROPPED: "Drop it",
    GoalCannotBeMetOption.LEAVE_OUT: "Some work",
    GoalCannotBeMetOption.OTHER_DAY: "The day",
}
"""
What the button of each answer to one reads.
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
    The question.
    """

    answers: tuple[OfferedOption, ...]
    """
    The answers to choose from.
    """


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
        labels = [ANSWER_LABELS[option.key] for option in document.options]
        room = self.limits.most_words - len(" ".join((text, *labels)).split())
        title = BeginningOfText(words=document.title, most_words=room).text
        return GoalQuestion(
            title=title,
            text=text,
            answers=tuple(
                OfferedOption(
                    path=PageDocumentPath(
                        collection=PageCollection.QUESTION_ANSWERS,
                        identifier=path.identifier,
                    ),
                    label=label,
                    confirmation=f"Saved: {title}",
                    option=option.key,
                    explanation=option.text,
                    needs=option.needs,
                )
                for label, option in zip(labels, document.options, strict=True)
            ),
        )
