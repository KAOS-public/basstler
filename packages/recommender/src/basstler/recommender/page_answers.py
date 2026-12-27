"""
The answers of the owner's page that change no other private file, kept as they were
given.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import HasPageAnswer
from basstler.recommender.priority_policy import UNSET_LEFT_OUT
from basstler.recommender.private_inputs import (
    BenefitJudgement,
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText
from basstler.recommender.wording import FullDay

# %% the place in the list


class RightPlace(StrEnum):
    """
    Where work belongs that stood at the wrong place of a list.
    """

    HIGHER = "higher"
    LOWER = "lower"
    NOT_HERE = "not_here"


class PlaceAnswer(HasWorkReference, HasPageAnswer):
    """
    The owner's word that work stood at the wrong place of a day's list.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day of the list.
    """

    right_place: RightPlace | None
    """
    Where it belongs, ``None`` when they did not say.
    """

    note: str | None
    """
    What they wrote about it.
    """


class NotNeededWord(StrEnum):
    """
    What the owner writes when they used something only because it was there.
    """

    CONVENIENCE = "convenien"
    NICE_TO_HAVE = "nice to have"
    WITHOUT_IT = "without it"
    DID_NOT_NEED = "did not need"
    DIDNT_NEED = "didn't need"
    NOT_NEEDED = "not needed"

    @classmethod
    def is_in(cls, *, text: str) -> bool:
        """
        :param text: What the owner wrote.
        :return: Whether it holds one of them.
        """
        written = text.casefold().replace("\u2019", "'")
        return any(word in written for word in cls)


class NotNeededAnswer(HasWorkReference, HasPageAnswer):
    """
    The owner's word that their work goes on without a piece of work.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day of the list.
    """

    words: str
    """
    What they wrote.
    """

    def lowered(
        self, *, judgements: Iterable[BenefitJudgement]
    ) -> tuple[BenefitJudgement, ...]:
        """
        :param judgements: How much the work helps whom.
        :return: They with a little at most.
        """
        reason = (
            f"You said on {FullDay(day=self.day).text} that your work goes on without "
            f"it: \u201c{self.words}\u201d"
        )
        return tuple(
            judgement.at_most_little(reason=reason) for judgement in judgements
        )


class SentenceAnswer(HasWorkReference, HasPageAnswer):
    """
    What the owner wrote when an entry asked them about its work.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day of the list.
    """

    words: str
    """
    The answer.
    """

    question: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the entry asked, ``None`` when the page does not say.
    """


# %% questions


class QuestionKind(StrEnum):
    """
    What a question of the page settles.
    """

    STILL_WANTED = "still_wanted"
    FINISHED = "finished"
    DECISION = "decision"
    WRONG_AREA = "wrong_area"
    FINISH_OR_CLOSE = "finish_or_close"
    REAL_DATE = "real_date"
    GOAL_PASSED = "goal_passed"
    GOAL_CANNOT_BE_MET = "goal_cannot_be_met"
    WHAT_LEARNED = "what_learned"
    WAITS_FOR = "waits_for"

    @property
    def is_about_day(self) -> bool:
        """
        Whether another day makes it another question.
        """
        return self in (
            QuestionKind.REAL_DATE,
            QuestionKind.GOAL_PASSED,
            QuestionKind.GOAL_CANNOT_BE_MET,
        )


class StillWantedOption(StrEnum):
    """
    The answers to whether work is still wanted.
    """

    KEEP = "keep"
    DROP = "drop"


class FinishedOption(StrEnum):
    """
    The answers to whether work is finished.
    """

    YES = "yes"
    PARTLY = "partly"
    NO = "no"


class DecisionOption(StrEnum):
    """
    The answers to whether the owner goes after a goal.
    """

    YES = "yes"
    NO = "no"
    LATER = "later"


class RealDateOption(StrEnum):
    """
    The answers to whether a day a plan names is a real one.
    """

    YES = "yes"
    NO = "no"


class WaitsForOption(StrEnum):
    """
    The answers to what work put off waits for.
    """

    YES = "yes"
    ANOTHER = "another"
    """
    The note names other work.
    """

    DAY = "day"
    LATER = "later"
    """
    It is not over yet, and nothing that is read can tell.
    """


class EndingOption(StrEnum):
    """
    The answers to how begun work ends.
    """

    FINISH = "finish"
    CLOSE = "close"
    LATER = "later"
    """
    It is an idea again.
    """


class GoalPassedOption(StrEnum):
    """
    The answers to what becomes of a goal, or of a result wanted, whose last day passed.
    """

    NEW_DAY = "new_day"
    ENDED = "ended"
    DROPPED = "dropped"


class GoalCannotBeMetOption(StrEnum):
    """
    The answers to what gives way where a goal's work takes longer than its time.
    """

    LEAVE_OUT = "leave_out"
    OTHER_DAY = "other_day"


class QuestionAnswer(HasPageAnswer):
    """
    The owner's answer to one question.
    """

    kind: QuestionKind
    """
    What the question settles.
    """

    title: str
    """
    The question.
    """

    option: str
    """
    The key of the option chosen.
    """

    option_text: str
    """
    What the option said.
    """

    answered_at: AwareDatetime
    """
    When it was answered.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The work it is about, ``None`` for a question about none.
    """

    goal_identifier: Annotated[str | None, Field(alias="goal"), UNSET_LEFT_OUT] = None
    """
    The goal it is about, ``None`` for a question about none.
    """

    about_day: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day it is about, ``None`` for a question about none.
    """

    preference_identifier: Annotated[
        str | None, Field(alias="preference"), UNSET_LEFT_OUT
    ] = None
    """
    The preference it is about, ``None`` for a question about none.
    """

    new_day: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day the owner chose with it, ``None`` when it asked for none.
    """

    note: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the owner wrote with it.
    """

    @property
    def work_name(self) -> str | None:
        """
        :attr:`work` in one letter case, ``None`` for a question about none.
        """
        if self.work is None:
            return None
        return WorkReferenceText().caseless_name_of(reference=self.work)

    @property
    def sentence(self) -> str | None:
        """
        :attr:`note` without the space around it, ``None`` when nothing is left.
        """
        return (self.note or "").strip() or None

    @property
    def keeps_work_wanted(self) -> bool:
        """
        Whether the owner said with it that they want its work.
        """
        return (self.kind, self.option) in (
            (QuestionKind.STILL_WANTED, StillWantedOption.KEEP),
            (QuestionKind.FINISH_OR_CLOSE, EndingOption.FINISH),
            (QuestionKind.FINISH_OR_CLOSE, EndingOption.LATER),
        )


# %% findings


class FindingVerdict(StrEnum):
    """
    What the owner thinks of something seen in how they work.
    """

    RIGHT = "right"
    WRONG = "wrong"
    TRY_IT = "try_it"


class FindingAnswer(HasPageAnswer):
    """
    The owner's answer to one weekly finding.
    """

    verdict: FindingVerdict
    """
    What they think of it.
    """

    answered_at: AwareDatetime
    """
    When it was answered.
    """

    note: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What they wrote with it.
    """


# %% the file


class PageAnswers(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.PAGE_ANSWERS.name)
):
    """
    Every such answer so far.
    """

    places: tuple[PlaceAnswer, ...] = ()
    """
    What stood at the wrong place.
    """

    not_needed: Annotated[
        tuple[NotNeededAnswer, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    What the owner said their work goes on without.
    """

    sentences: Annotated[
        tuple[SentenceAnswer, ...], Field(exclude_if=lambda given: not given)
    ] = ()
    """
    What the owner answered the entries that asked them something.
    """

    questions: tuple[QuestionAnswer, ...] = ()
    """
    The answered questions.
    """

    findings: tuple[FindingAnswer, ...] = ()
    """
    The answered findings.
    """

    def last_day_wanted(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The last day the owner said they still want it, ``None`` when they
            never did.
        """
        return max(
            (
                answer.answered_at.date()
                for answer in self.questions
                if answer.keeps_work_wanted and answer.work_name == work_name
            ),
            default=None,
        )

    def last_day_dropped(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The last day the owner said they do not want it, ``None`` when they
            never did.
        """
        return max(
            (
                answer.answered_at.date()
                for answer in self.questions
                if (answer.kind, answer.option)
                == (QuestionKind.STILL_WANTED, StillWantedOption.DROP)
                and answer.work_name == work_name
            ),
            default=None,
        )

    def last_day_answered_about(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The last day the owner answered anything about it here, ``None`` when
            they never did.
        """
        return max(
            (
                *(
                    answer.answered_at.date()
                    for answer in self.questions
                    if answer.work_name == work_name
                ),
                *(
                    given.day
                    for given in (*self.places, *self.sentences)
                    if given.work_name == work_name
                ),
            ),
            default=None,
        )

    def last_ending_of(self, *, work_name: str) -> QuestionAnswer | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The owner's last word on how it ends, ``None`` when they gave none.
        """
        return max(
            (
                answer
                for answer in self.questions
                if answer.kind is QuestionKind.FINISH_OR_CLOSE
                and answer.work_name == work_name
            ),
            key=lambda answer: answer.answered_at,
            default=None,
        )

    def confirmed_day_of(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The first day its plan names that the owner last said is real,
            ``None`` without one.
        """
        last_option_by_day = {
            answer.about_day: answer.option
            for answer in sorted(self.questions, key=lambda answer: answer.answered_at)
            if answer.kind is QuestionKind.REAL_DATE
            and answer.about_day is not None
            and answer.work_name == work_name
        }
        return min(
            (
                about_day
                for about_day, option in last_option_by_day.items()
                if option == RealDateOption.YES
            ),
            default=None,
        )

    def has_answer_about_day(self, *, work_name: str, about_day: date) -> bool:
        """
        :param work_name: A piece of work, its name in lower case.
        :param about_day: A day its plan names.
        :return: Whether the owner said if the day is real.
        """
        return any(
            answer.kind is QuestionKind.REAL_DATE
            and answer.work_name == work_name
            and answer.about_day == about_day
            for answer in self.questions
        )

    def changes_of_goal(self, *, goal_identifier: str) -> tuple[QuestionAnswer, ...]:
        """
        :param goal_identifier: A goal.
        :return: The owner's answers on what becomes of it once it passed or cannot be
            met, the earliest first.
        """
        return tuple(
            sorted(
                (
                    answer
                    for answer in self.questions
                    if answer.kind
                    in (QuestionKind.GOAL_PASSED, QuestionKind.GOAL_CANNOT_BE_MET)
                    and answer.goal_identifier == goal_identifier
                ),
                key=lambda answer: answer.answered_at,
            )
        )

    def last_answer_about_preference(self, *, identifier: str) -> QuestionAnswer | None:
        """
        :param identifier: A preference.
        :return: The owner's last word on whether they still want it, ``None`` when they
            were never asked.
        """
        return max(
            (
                answer
                for answer in self.questions
                if answer.preference_identifier == identifier
            ),
            key=lambda answer: answer.answered_at,
            default=None,
        )

    def last_decision_about(self, *, goal_identifier: str) -> QuestionAnswer | None:
        """
        :param goal_identifier: A goal.
        :return: The owner's last answer on whether they go after it, ``None`` without
            one.
        """
        return max(
            (
                answer
                for answer in self.questions
                if answer.kind is QuestionKind.DECISION
                and answer.goal_identifier == goal_identifier
            ),
            key=lambda answer: answer.answered_at,
            default=None,
        )
