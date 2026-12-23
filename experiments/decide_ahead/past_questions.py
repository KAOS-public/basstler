"""
The questions sessions put to the owner and the decisions they took themselves, as noted
in ``data/``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.orchestration.question_sorting import Question, UserOnlySubject
from basstler.text_file import TextFile

# %% the files


class ExperimentFile(PathEnumeration):
    """
    The files the experiment reads and writes.
    """

    QUESTIONS = Path(__file__).parent / "data" / "questions.json"
    """
    Questions put to the owner in review threads.
    """

    WRITTEN_DECISIONS = Path(__file__).parent / "data" / "written_decisions.json"
    """
    Decisions sessions took themselves and wrote in a pull request's description.
    """

    PAGE_TEMPLATE = Path(__file__).parent / "questions.html.jinja"
    """
    The template of the page.
    """

    PAGE = Path(__file__).parent / "questions.html"
    """
    The page that shows the past questions by kind.
    """


# %% what was noted without knowing the answer


class Part(StrEnum):
    """
    The half of the data an entry belongs to.
    """

    OLDER = "older"
    """
    The half the rules were settled on.
    """

    NEWER = "newer"
    """
    The half they were tested on once.
    """


class RecommendationKind(StrEnum):
    """
    How the session showed which option it would take.
    """

    STATED = "stated"
    """
    It said so.
    """

    DEFAULT = "default"
    """
    It had already taken the option, and offered to change it.
    """

    NONE = "none"
    """
    It showed no leaning.
    """


class ReservedChoice(StrEnum):
    """
    A choice basstler's delegation reserves to the user.
    """

    SCOPE_CHANGE = "scope-change"
    """
    What is built, or whether it is built here or elsewhere.
    """

    NEW_DEPENDENCY = "new-dependency"
    """
    A library the project does not require yet.
    """

    RULE_EXCEPTION = "rule-exception"
    """
    A departure from a rule of the project.
    """


class UndoReach(StrEnum):
    """
    What going back after the recommended option would touch.
    """

    SAME_BRANCH = "same-branch"
    """
    Commits of the one pull request.
    """

    OTHER_BRANCHES = "other-branches"
    """
    Other pull requests or plans too.
    """

    NEVER = "never"
    """
    There is no going back.
    """


class Facts(ValidatedJSONModel):
    """
    What ``FACTS_GUIDE.md`` asks about a choice.
    """

    recommendation: RecommendationKind
    """
    How the recommendation was shown.
    """

    concerns: tuple[UserOnlySubject, ...]
    """
    The subjects of the choice that are the user's alone.
    """

    reserved: tuple[ReservedChoice, ...]
    """
    The reserved choices it is one of.
    """

    only_owner_knows: bool
    """
    Whether only the owner could know the answer.
    """

    smaller_than_asked: bool
    """
    Whether the recommended option does less than the owner had asked.
    """

    settled_by_rule: str
    """
    The project's rule that picks an option, empty without one.
    """

    seen_by_users: bool
    """
    Whether the options differ in something users meet.
    """

    undo: UndoReach
    """
    What going back would touch.
    """

    def question(self, *, title: str) -> Question:
        """
        :param title: The choice in a few words.
        :return: The question as the ``decide-ahead`` command sorts it.
        """
        return Question(
            text=title,
            recommended_option=(
                None if self.recommendation is RecommendationKind.NONE else title
            ),
            subjects=self.concerns,
            only_the_user_knows=self.only_owner_knows,
            cannot_be_undone=self.undo is UndoReach.NEVER,
            leaves_work_for_later=ReservedChoice.SCOPE_CHANGE in self.reserved,
            users_see_difference=self.seen_by_users,
        )


# %% what came of it


class Outcome(StrEnum):
    """
    What the owner made of a question.
    """

    AS_RECOMMENDED = "as_recommended"
    """
    The recommended option was taken.
    """

    DIFFERENTLY = "differently"
    """
    Another option was taken.
    """

    ANSWERED_NO_RECOMMENDATION = "answered_no_recommendation"
    """
    The owner answered, but nothing had been recommended.
    """

    ASKED_BACK = "asked_back"
    """
    The owner asked something back, and no decision shows.
    """

    UNKNOWN = "unknown"
    """
    Nothing in the thread shows an answer.
    """


class AnswerSource(StrEnum):
    """
    Where the answer shows.
    """

    OWNER = "owner"
    """
    In the owner's own words in the thread.
    """

    SESSION_REPORT = "session_report"
    """
    In a session's later report of an answer given in the chat.
    """

    SESSION_WENT_ON = "session_went_on"
    """
    Only in what the session did next.
    """

    NONE = "none"
    """
    Nowhere.
    """


class Answer(ValidatedJSONModel):
    """
    What a reader of the whole thread noted.
    """

    outcome: Outcome
    """
    What the owner made of the question.
    """

    source: AnswerSource
    """
    Where that shows.
    """

    answered_at: datetime | None
    """
    When the first comment showing the answer was written.
    """

    done_at: datetime | None
    """
    When the session said the answer was carried out.
    """

    asked_what_recommend: bool
    """
    Whether the owner first asked the session what it recommends.
    """

    merged_at: datetime | None
    """
    When the pull request landed.
    """

    read_by_author_before: bool
    """
    Whether the experiment's author had read the thread before stating the hypotheses.
    """


class PastChoice(ValidatedJSONModel, ABC):
    """
    A choice whose facts were noted, and what the owner made of it.
    """

    part: Part
    """
    The half of the data it belongs to.
    """

    title: str
    """
    The choice in a few words of the reader's own.
    """

    url: str
    """
    Where it was written.
    """

    facts: Facts
    """
    What was noted without knowing the outcome.
    """

    @property
    @abstractmethod
    def was_changed(self) -> bool | None:
        """
        Whether the owner wanted something else, ``None`` when that is not known.
        """

    @property
    def past_question(self) -> Question:
        """
        The choice as the ``decide-ahead`` command sorts it.
        """
        return self.facts.question(title=self.title)


class End(StrEnum):
    """
    Whether a question turned out to need the owner.
    """

    HELD = "the recommended option held"
    """
    The owner took it, or it landed unopposed.
    """

    CHANGED = "the owner wanted something else"
    """
    Going ahead would have been undone.
    """

    NOTHING_RECOMMENDED = "nothing was recommended"
    """
    There was nothing to go ahead with.
    """

    NOT_KNOWN = "no answer to be seen"
    """
    The thread does not show what became of it.
    """


class PastQuestion(PastChoice):
    """
    A question a session put to the owner in a review thread.
    """

    pull_request: int
    """
    The number of the pull request the thread belongs to.
    """

    asked_at: datetime
    """
    When the question was written.
    """

    answer: Answer
    """
    What came of it.
    """

    @property
    def owner_answered(self) -> bool:
        """
        Whether the owner's word is seen, itself or as a session reported it.
        """
        return self.answer.source in (AnswerSource.OWNER, AnswerSource.SESSION_REPORT)

    @property
    def held_in_silence(self) -> bool:
        """
        Whether the option taken already landed without an answer in the thread.
        """
        return (
            self.answer.outcome is Outcome.UNKNOWN
            and self.facts.recommendation is RecommendationKind.DEFAULT
            and self.answer.merged_at is not None
        )

    @property
    def was_changed(self) -> bool | None:
        if self.facts.recommendation is RecommendationKind.NONE:
            return None
        if self.answer.outcome is Outcome.DIFFERENTLY:
            return True
        if self.answer.outcome is Outcome.AS_RECOMMENDED or self.held_in_silence:
            return False
        return None

    @property
    def end(self) -> End:
        """
        Whether the question turned out to need the owner.
        """
        if self.facts.recommendation is RecommendationKind.NONE:
            return End.NOTHING_RECOMMENDED
        if self.was_changed is None:
            return End.NOT_KNOWN
        return End.CHANGED if self.was_changed else End.HELD

    @property
    def waiting_time(self) -> timedelta | None:
        """
        From the question to the owner's own answer, ``None`` without one in the thread.
        """
        if self.answer.source is not AnswerSource.OWNER:
            return None
        return self.answer.answered_at - self.asked_at

    @property
    def saved_waiting(self) -> timedelta | None:
        """
        The waiting that starting ahead would have saved: only for an option that was
        proposed, not yet taken, and that the owner then took.
        """
        if (
            self.facts.recommendation is RecommendationKind.STATED
            and self.owner_answered
            and self.was_changed is False
        ):
            return self.waiting_time
        return None

    @property
    def redoing_time(self) -> timedelta | None:
        """
        From the owner's own answer to the session's report that it is done.
        """
        if self.waiting_time is None or self.answer.done_at is None:
            return None
        return self.answer.done_at - self.answer.answered_at

    @classmethod
    def read_all(cls) -> tuple[PastQuestion, ...]:
        """
        :return: Every question noted, oldest first.
        """
        return TypeAdapter(tuple[cls, ...]).validate_json(
            TextFile(path=ExperimentFile.QUESTIONS).read()
        )


class OwnerReaction(StrEnum):
    """
    What the owner's later review comments did to a written-down decision.
    """

    CHANGED = "changed"
    """
    Asked for something else.
    """

    QUESTIONED = "questioned"
    """
    Asked about it, and wanted nothing else.
    """

    SILENT = "silent"
    """
    Said nothing about it.
    """


class WrittenDecision(PastChoice):
    """
    A decision a session took itself and wrote in its pull request's description.
    """

    is_decision: bool
    """
    Whether the line is a choice at all, and not a plain statement.
    """

    owner: OwnerReaction
    """
    What the owner's later comments did to it.
    """

    @property
    def was_changed(self) -> bool | None:
        return self.owner is OwnerReaction.CHANGED

    @classmethod
    def read_all(cls) -> tuple[WrittenDecision, ...]:
        """
        :return: Every line that is a choice.
        """
        return tuple(
            decision
            for decision in TypeAdapter(tuple[cls, ...]).validate_json(
                TextFile(path=ExperimentFile.WRITTEN_DECISIONS).read()
            )
            if decision.is_decision
        )
