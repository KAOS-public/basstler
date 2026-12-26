"""
What the documents of the owner's page hold: those a morning's run writes for it and the
answers it stores.
"""

from __future__ import annotations

from dataclasses import field, replace
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import AwareDatetime, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel

from basstler.github.repository import HasRepository
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.counted_needs import NeedSource, ReviewLinkCertainty
from basstler.recommender.goals import GoalFit, WorkResult
from basstler.recommender.noted_work import (
    CountOrigin,
    NotedArea,
    NotedKind,
    NotedLength,
)
from basstler.recommender.owner_settings import ShareCounts
from basstler.recommender.page_answers import (
    FindingVerdict,
    QuestionKind,
    RightPlace,
    WaitsForOption,
)
from basstler.recommender.priority_policy import UNSET_LEFT_OUT
from basstler.recommender.private_inputs import (
    CalendarDayText,
    LostTime,
    NeedStrength,
    PreferenceDirection,
)
from basstler.recommender.snoozed_work import ReturnCondition
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.work_reference import WorkNamedInFile
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import WrittenTaskKind
from basstler.recommender.written_day import NUMBERED_DAY

KNOWN_FIRST = Field(union_mode="left_to_right")
"""
How a word of the page is read: as one of the known ones, else as the text it is, so that
it can be reported.
"""

type PageDay = Annotated[date, CalendarDayText()]
"""
A day of the page's documents.
"""


class ListDayText(CalendarDayText):
    """
    The day of a list, or the words an entry has in its place once it left the list.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> date | None:
        """
        :return: ``None`` for words.
        """
        if NUMBERED_DAY.fullmatch(str(value)) is None:
            return None
        return super().read(value=value, read=read)


class PageDocument(ValidatedJSONModel, config=ConfigDict(alias_generator=to_camel)):
    """
    A document of the page, or a part of one, with the page's spelling of its keys.
    """


class PageWritten(ValidatedJSONModel):
    """
    A document of the page, or a part of one, that spells its keys as the files do.
    """


# %% links


class LinkKind(StrEnum):
    """
    What a link opens.
    """

    PLAN_ITEM = "plan_item"
    PULL_REQUEST = "pull_request"
    ISSUE = "issue"
    PAGE = "page"
    PAPER = "paper"


class PageLink(PageWritten):
    """
    The way to a piece of work the page names, with how it stands.
    """

    kind: LinkKind
    """
    What it opens.
    """

    title: str
    """
    What is there.
    """

    url: str
    """
    Its address.
    """

    state: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    How it stands, in words ready to show, ``None`` when that was not read.
    """

    read_at: Annotated[AwareDatetime | None, UNSET_LEFT_OUT] = None
    """
    When :attr:`state` was read, ``None`` when nothing says.
    """


type NamedWork = PageLink | str
"""
A piece of work by its link, or by its title alone where it has no page.
"""

HIDDEN_WHEN_EMPTY = Field(exclude_if=lambda given: not given)
"""
Marks a field written only when it holds something.
"""


# %% answers


class HasAnswerTimes(PageDocument):
    """
    A document that stores an answer of the owner.
    """

    at: AwareDatetime
    """
    When it was first given.
    """

    changed_at: AwareDatetime | None = field(default=None, kw_only=True)
    """
    When it was last changed, ``None`` when it never was.
    """

    undone: bool = field(default=False, kw_only=True)
    """
    Whether the owner took it back.
    """

    @property
    def last_change(self) -> AwareDatetime:
        """
        When it got the words it has.
        """
        return self.changed_at or self.at

    def taken_back(self, *, at: datetime) -> Self:
        """
        :param at: When the owner takes it back.
        :return: What is stored then.
        """
        return replace(self, undone=True, changed_at=at)


class FeedbackAction(StrEnum):
    """
    The buttons under an entry of the list.
    """

    NEEDED = "needed"
    NOT_NOW = "not_now"
    WRONG_RANK = "wrong_rank"
    DONE = "done"
    ANSWER = "answer"
    """
    Not a button but the sentence an entry asks for.
    """


class PutOffUntil(StrEnum):
    """
    The choices of when work put off comes back.
    """

    TOMORROW = "tomorrow"
    NEXT_WEEK = "next_week"
    AFTER = "after"
    NEVER = "never"
    DAY = "day"
    """
    The day chosen with it.
    """


class FeedbackDetail(PageDocument):
    """
    What the owner added to one of the buttons; each button asks for some of it.
    """

    strength: Annotated[NeedStrength | str | None, KNOWN_FIRST] = None
    """
    How much the entry was needed.
    """

    instead: str | None = None
    """
    What they did instead.
    """

    doing: str | None = None
    """
    What they were doing.
    """

    cost: Annotated[LostTime | str | None, KNOWN_FIRST] = None
    """
    What it cost.
    """

    until: Annotated[PutOffUntil | str | None, KNOWN_FIRST] = None
    """
    Until when the work is put off.
    """

    until_day: PageDay | None = None
    """
    The day it comes back, ``None`` when they gave none.
    """

    after: str | None = None
    """
    What has to happen before.
    """

    should: Annotated[RightPlace | str | None, KNOWN_FIRST] = None
    """
    Where the entry belongs.
    """

    note: str | None = None
    """
    What they wrote.
    """


class FeedbackDocument(HasAnswerTimes):
    """
    One button pressed under one entry of one day's list.
    """

    item: str
    """
    The entry's document among the recommendations.
    """

    day: PageDay
    """
    The day of the list.
    """

    action: Annotated[FeedbackAction | str, KNOWN_FIRST]
    """
    The button.
    """

    detail: FeedbackDetail = FeedbackDetail()
    """
    What they added.
    """


class NeedDocument(HasAnswerTimes):
    """
    Something the owner missed, written down on the page.
    """

    problem: str
    """
    What went wrong, in their words.
    """

    doing: str | None = None
    """
    What they were doing.
    """

    strength: Annotated[NeedStrength | str | None, KNOWN_FIRST] = None
    """
    How much it was needed solved.
    """

    cost: Annotated[LostTime | str | None, KNOWN_FIRST] = None
    """
    What it cost.
    """

    has_solution: bool | None = None
    """
    Whether they have a solution in mind.
    """

    instead: str | None = None
    """
    What they did instead.
    """

    solution: str | None = None
    """
    The solution they have in mind.
    """

    ready_by: PageDay | None = None
    """
    The day they need it solved by, ``None`` when they gave none.
    """


class PreferenceDocument(HasAnswerTimes):
    """
    What the owner wants more or less of for a while.
    """

    text: str
    """
    The wish in their words.
    """

    direction: Annotated[PreferenceDirection | str, KNOWN_FIRST]
    """
    Whether matching work moves up or down.
    """

    until: Annotated[PageDay | None, BeforeValidator(lambda given: given or None)] = (
        None
    )
    """
    The last day it has an effect, ``None`` until the owner changes it.
    """

    area: str | None = None
    """
    The area it is about, in the page's words.
    """

    ended: Any = None
    """
    Set once they ended it early.
    """

    replaced_direction: PreferenceDirection | None = None
    """
    The direction it had before, ``None`` for none.
    """

    def taken_back(self, *, at: datetime) -> Self:
        """
        :meth:`HasAnswerTimes.taken_back`, with the wish it replaced holding again.
        """
        if self.replaced_direction is None:
            return super().taken_back(at=at)
        return replace(
            self,
            text=self.text.replace(self.direction, self.replaced_direction, 1),
            direction=self.replaced_direction,
            replaced_direction=None,
            changed_at=at,
        )


class PairVerdict(StrEnum):
    """
    The answers to which of two pieces of work helps more.
    """

    LEFT = "left"
    RIGHT = "right"
    SAME = "same"
    CANNOT_TELL = "cannot_tell"


class ComparedSide(PageDocument):
    """
    One of the two pieces of work compared.
    """

    title: str
    """
    What it gives, in simple words.
    """

    text: str | None = None
    """
    More about it, ``None`` for nothing.
    """


class PairDocument(PageDocument):
    """
    One comparison the page asks.
    """

    left: ComparedSide
    """
    The work shown on the left.
    """

    right: ComparedSide
    """
    The work shown on the right.
    """

    question: str | None = None
    """
    What is asked, ``None`` for the page's own words.
    """

    set: str | None = None
    """
    The set it is asked in; the page asks one set after another.
    """

    order: int = 1
    """
    Its place in the set.
    """


class PairAnswerDocument(HasAnswerTimes):
    """
    The answer to one comparison.
    """

    answer: Annotated[PairVerdict | str, KNOWN_FIRST]
    """
    Which one they chose.
    """


class QuestionAnswerDocument(HasAnswerTimes):
    """
    The answer to one question.
    """

    option: str
    """
    The key of the option chosen.
    """

    note: str | None = None
    """
    What they wrote with it.
    """

    day: PageDay | None = None
    """
    The day they chose with it, ``None`` when they chose none.
    """

    @property
    def sentence(self) -> str | None:
        """
        :attr:`note` without the space around it, ``None`` when nothing is left.
        """
        return (self.note or "").strip() or None


class FindingAnswerDocument(HasAnswerTimes):
    """
    The answer to one weekly finding.
    """

    answer: Annotated[FindingVerdict | str, KNOWN_FIRST]
    """
    What they think of it.
    """

    note: str | None = None
    """
    What they wrote with it.
    """


class SettingAnswerDocument(HasAnswerTimes):
    """
    The value the owner chose for one setting.
    """

    value: Any
    """
    The value.
    """


class WorkNoteDocument(HasAnswerTimes):
    """
    Work the owner noted that the page never listed.
    """

    day: PageDay
    """
    When it was done.
    """

    area: Annotated[NotedArea | str, KNOWN_FIRST]
    """
    What it was for.
    """

    kind: Annotated[NotedKind | str, KNOWN_FIRST]
    """
    What they did.
    """

    length: Annotated[NotedLength | str, KNOWN_FIRST]
    """
    How long it took.
    """

    text: str | None = None
    """
    What it was, in their words.
    """


class RemarkDocument(HasAnswerTimes):
    """
    What the owner would change about their list, which no rule reads.
    """

    text: str
    """
    Their words.
    """

    outcome: str | None = None
    """
    What became of it, ``None`` until somebody read it and wrote that here.
    """


# %% today's list


class HeldBackPreference(PageWritten):
    """
    A preference that a limit keeps from having its whole effect.
    """

    preference: str
    """
    The preference.
    """

    text: str
    """
    What holds it back, in words.
    """

    setting: str
    """
    The setting that changes the limit.
    """


class CountedReason(PageDocument):
    """
    Work left out of the list for one reason.
    """

    reason: str
    """
    The reason, in plain words.
    """

    count: int
    """
    How many pieces.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    Some of them, where the owner put them there.
    """


class AreaShare(PageDocument):
    """
    What one area took and takes of the week.
    """

    area: str
    """
    The area, in the page's words.
    """

    done: float
    """
    The points done this week, counted as :attr:`TodayDocument.share_counts` says.
    """

    planned: float
    """
    The points today's list adds.
    """

    my_time: Annotated[float | None, Field(alias=ShareCounts.MY_TIME)] = None
    """
    The points of what the owner did themselves this week, ``None`` when not known.
    """

    landed_work: Annotated[float | None, Field(alias=ShareCounts.LANDED_WORK)] = None
    """
    The points of all work merged this week, ``None`` when not known.
    """

    noted: Annotated[float, HIDDEN_WHEN_EMPTY] = 0
    """
    How many points of :attr:`my_time` the owner noted by hand.
    """

    least: Annotated[float | None, UNSET_LEFT_OUT] = None
    """
    The least points of the week, ``None`` without a least share.
    """

    most: Annotated[float | None, UNSET_LEFT_OUT] = None
    """
    The most points of the week, ``None`` without a most share.
    """


class CountedWords(PageDocument):
    """
    One piece of work a week's numbers hold.
    """

    day: PageDay
    """
    When it was done.
    """

    area: str
    """
    The area, in the page's words.
    """

    points: float
    """
    What it counts.
    """

    origin: CountOrigin
    """
    What says so, in words to show.
    """

    text: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What it was, ``None`` when nothing says.
    """


class FactSource(PageWritten):
    """
    Where facts of the list come from.
    """

    name: str
    """
    The source, in plain words.
    """

    read_at: AwareDatetime | None
    """
    When it was last read, ``None`` when it never was.
    """

    problem: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Why it could not be read this time.
    """


class PlainFinding(PageDocument):
    """
    Something the owner has to know about the list.
    """

    text: str
    """
    What it is, in plain words.
    """

    fix: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What they can do about it.
    """


class TodayDocument(PageDocument):
    """
    The day's list as a whole.
    """

    made_at: AwareDatetime
    """
    When it was made.
    """

    day: PageDay
    """
    The day it is for.
    """

    shown: int
    """
    How many entries it has.
    """

    total: int
    """
    How much open work there is.
    """

    hidden: tuple[CountedReason, ...]
    """
    The work that could not be listed; the rest of :attr:`total` had no place today.
    """

    note: str
    """
    What the list was made from.
    """

    footer: str
    """
    What stands at the end of the page.
    """

    shares: tuple[AreaShare, ...] = ()
    """
    This week's points by area.
    """

    sources: tuple[FactSource, ...] = ()
    """
    Where the facts come from.
    """

    findings: tuple[PlainFinding, ...] = ()
    """
    What they have to know, at most three.
    """

    share_counts: Annotated[ShareCounts, Field(alias="share_counts")] = (
        ShareCounts.MY_TIME
    )
    """
    What the limits of :attr:`shares` are made of.
    """

    counted: tuple[CountedWords, ...] = ()
    """
    What the owner did this week, each piece with what says so, the latest first.
    """

    states: Annotated[
        dict[WorkState, int], Field(exclude_if=lambda given: not given)
    ] = field(default_factory=dict)
    """
    How much open work has reached each state.
    """

    half_finished: Annotated[
        tuple[PageLink, ...], Field(alias="half_finished"), HIDDEN_WHEN_EMPTY
    ] = ()
    """
    The work somebody began and nothing aims, the latest changed first.
    """

    preferences_held_back: Annotated[
        tuple[HeldBackPreference, ...],
        Field(alias="preferences_held_back"),
        HIDDEN_WHEN_EMPTY,
    ] = ()
    """
    The preferences a limit holds back today.
    """


# %% recommendations


class ShownReason(PageDocument):
    """
    One reason an entry is on the list.
    """

    text: str
    """
    The reason, in one or two plain sentences.
    """

    basis: str
    """
    What it rests on, in the page's words.
    """

    url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Where it can be checked.
    """


class ShownStart(PageDocument):
    """
    How an entry is taken up.
    """

    url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The page to open.
    """

    command: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The command to run.
    """

    text: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What to do first.
    """


class NamedInReview(PageWritten):
    """
    A review in which the owner named the problem behind an entry.
    """

    url: str
    """
    The page of the comment.
    """

    certainty: Annotated[
        ReviewLinkCertainty,
        Field(exclude_if=lambda known: known is ReviewLinkCertainty.SURE),
    ] = ReviewLinkCertainty.SURE
    """
    Whether the entry is known to come from it.
    """


class ShownGoal(PageWritten):
    """
    The goal an entry serves.
    """

    title: str
    """
    The goal.
    """

    deadline: PageDay
    """
    Its last day.
    """

    days_left: int
    """
    The days until then.
    """

    fits: GoalFit | None
    """
    Whether its open work fits before, ``None`` when that is unknown.
    """


class RecommendationDocument(PageDocument):
    """
    One entry of the list.
    """

    area: str
    """
    The area, in the page's words.
    """

    title: str
    """
    What the work is.
    """

    order: int
    """
    Its place, 1 for the first.
    """

    effort: str
    """
    What it takes, in plain words.
    """

    reasons: tuple[ShownReason, ...]
    """
    Why it is on the list.
    """

    helps: dict[str, Any]
    """
    How much it helps with what, ``None`` where nobody knows.
    """

    day: Annotated[date | None, ListDayText(), UNSET_LEFT_OUT] = None
    """
    The day of the list it stands on, ``None`` once it stands on none.
    """

    start: ShownStart | None = None
    """
    How to begin, ``None`` when nothing says.
    """

    details: Any = None
    """
    More about it, unfolded on demand.
    """

    task_kind: WrittenTaskKind = None
    """
    What the owner does.
    """

    question: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What they answer in one sentence, ``None`` for an entry to work on.
    """

    minutes: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    How long it takes.
    """

    goal: Annotated[ShownGoal | None, UNSET_LEFT_OUT] = None
    """
    The goal it serves.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The work as the private files name it, which the page does not show.
    """

    points_by_area: Annotated[dict[str, float] | None, UNSET_LEFT_OUT] = None
    """
    What it counts towards each of the policy's areas once done, not shown either.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    Where it can be seen and how it stands there.
    """

    needed_first_for: Annotated[
        tuple[NamedWork, ...], Field(alias="needed_first_for"), HIDDEN_WHEN_EMPTY
    ] = ()
    """
    The work that waits for it.
    """

    next_action: Annotated[str | None, Field(alias="next_action"), UNSET_LEFT_OUT] = (
        None
    )
    """
    What to do first, in one sentence, ``None`` when nothing says.
    """

    why_new: Annotated[tuple[str, ...], Field(alias="why_new"), HIDDEN_WHEN_EMPTY] = ()
    """
    Why it is offered now although it is a new idea, none for any other entry.
    """

    state: Annotated[WorkState | None, UNSET_LEFT_OUT] = None
    """
    How far it is from an end.
    """

    came_from: Annotated[
        tuple[NamedInReview, ...], Field(alias="came_from"), HIDDEN_WHEN_EMPTY
    ] = ()
    """
    The reviews that named the problem behind it, one for each pull request.
    """

    problem: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    That problem, ``None`` when no review named one.
    """

    days: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    On how many days it was named in them.
    """


# %% questions


class AnswerNeed(StrEnum):
    """
    What an answer lacks an effect without.
    """

    DAY = "day"
    """
    A day, chosen in a date field that holds the question's proposed day where it has
    one.
    """

    SENTENCE = "sentence"
    """
    One sentence in the note.
    """

    WORK = "work"
    """
    The owner's word that the work found by the note is the one they mean.
    """


class QuestionOption(PageDocument):
    """
    One answer a question offers.
    """

    key: str
    """
    What the answer stores.
    """

    text: str
    """
    What the owner reads.
    """

    recommended: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether it is the one recommended.
    """

    needs: Annotated[AnswerNeed | None, UNSET_LEFT_OUT] = None
    """
    What has to be given with it, ``None`` for nothing.
    """


class QuestionProof(PageDocument):
    """
    Why a question is asked, to check.
    """

    text: str
    """
    What was seen.
    """

    url: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Where.
    """


class QuestionDocument(PageWritten):
    """
    One question to the owner.
    """

    day: PageDay
    """
    The day of the list it stands beside.
    """

    order: int
    """
    Its place among the day's questions.
    """

    kind: Annotated[QuestionKind | str, KNOWN_FIRST]
    """
    What it settles.
    """

    title: str
    """
    What it is about.
    """

    text: str
    """
    The question.
    """

    options: tuple[QuestionOption, ...]
    """
    The answers offered.
    """

    note_allowed: bool = False
    """
    Whether they may write something with the answer.
    """

    why: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the answer changes.
    """

    proof: Annotated[QuestionProof | None, UNSET_LEFT_OUT] = None
    """
    Why it is asked.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The work as the private files name it, which the page does not show.
    """

    goal: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The goal it is about, by its name in the goals file, ``None`` for a question about
    none; not shown either, as what follows.
    """

    asked_on: Annotated[PageDay | None, UNSET_LEFT_OUT] = None
    """
    The day it was first asked, ``None`` where only :attr:`day` says.
    """

    about_day: Annotated[PageDay | None, UNSET_LEFT_OUT] = None
    """
    The day it is about, ``None`` for a question about none.
    """

    result: Annotated[WorkResult | None, UNSET_LEFT_OUT] = None
    """
    What the work leaves behind once finished, ``None`` when nothing says.
    """

    proposed_day: Annotated[PageDay | None, UNSET_LEFT_OUT] = None
    """
    The day to finish by when the answer names none, ``None`` when none is proposed.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    Where what it is about can be seen.
    """

    returns_after: Annotated[
        ReturnCondition | None, Field(alias="returns_after"), UNSET_LEFT_OUT
    ] = None
    """
    What work put off most likely waits for, ``None`` for any other question.
    """

    preference: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The preference it is about, ``None`` for a question about none.
    """

    def option_of(self, *, key: str) -> QuestionOption | None:
        """
        :param key: What an answer stored.
        :return: The option the owner chose, ``None`` when it was not offered.
        """
        return next((option for option in self.options if option.key == key), None)

    def need_left_by(
        self, *, answer: QuestionAnswerDocument, answered_on: date
    ) -> AnswerNeed | None:
        """
        :param answer: An answer to it.
        :param answered_on: The day it was given.
        :return: What the option chosen needs and the answer lacks, ``None`` for nothing.
            A proposed day holds for an answer without any word on the day; one with a
            note may mean another, so the owner is asked.
        """
        if self.kind is QuestionKind.WAITS_FOR:
            return self._need_left_to_wait(answer=answer, answered_on=answered_on)
        option = self.option_of(key=answer.option)
        if option is None or option.needs is None:
            return None
        if option.needs is AnswerNeed.SENTENCE:
            return None if answer.sentence else AnswerNeed.SENTENCE
        if answer.day is not None:
            return AnswerNeed.DAY if answer.day < answered_on else None
        is_proposal_taken = self.proposed_day is not None and not answer.sentence
        return None if is_proposal_taken else AnswerNeed.DAY

    @staticmethod
    def _need_left_to_wait(
        *, answer: QuestionAnswerDocument, answered_on: date
    ) -> AnswerNeed | None:
        """
        :param answer: An answer to what work put off waits for.
        :param answered_on: The day it was given.
        :return: What it lacks: a day to come, or for other work its name and then the
            owner's word that the right one was found.
        """
        if answer.option == WaitsForOption.DAY:
            is_day_to_come = answer.day is not None and answer.day >= answered_on
            return None if is_day_to_come else AnswerNeed.DAY
        if answer.option == WaitsForOption.ANOTHER:
            return AnswerNeed.WORK if answer.sentence else AnswerNeed.SENTENCE
        return None


# %% weeks


class AreaPoints(PageDocument):
    """
    The points of one area in one week.
    """

    area: str
    """
    The area, in the page's words.
    """

    points: float
    """
    The points.
    """


class PlannedWeek(PageDocument):
    """
    One week of the plan.
    """

    monday: PageDay
    """
    Its first day.
    """

    capacity: float
    """
    The points it holds.
    """

    areas: tuple[AreaPoints, ...]
    """
    How they are planned.
    """


class PlannedGoal(PageDocument):
    """
    One goal of the plan.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its name in the goals file.
    """

    title: str
    """
    The goal.
    """

    area: str
    """
    Its area, in the page's words.
    """

    deadline: PageDay
    """
    Its last day.
    """

    start_by: PageDay | None
    """
    The last day to begin what is open, ``None`` when that is unknown.
    """

    open_points: float | None
    """
    The points still open, ``None`` when unknown.
    """

    ready_points: float | None
    """
    Those of them that can start now, ``None`` when unknown.
    """

    fits: GoalFit | None
    """
    Whether it fits, ``None`` when that is unknown.
    """

    fits_as_planned: Annotated[GoalFit | None, UNSET_LEFT_OUT] = None
    """
    Whether it would at the planned pace, ``None`` when its pieces are not known.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    Its open pieces.
    """

    note: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What else to know.
    """


class ShownPace(PageDocument):
    """
    How many points a week an area, or all of them, take.
    """

    finished: WeeklyPace | None
    """
    Those of the last weeks, ``None`` when too few of them have finished work.
    """

    area: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The area, in the page's words, ``None`` for all of them.
    """

    planned: Annotated[float | None, UNSET_LEFT_OUT] = None
    """
    The points planned for a week, ``None`` for all areas together.
    """


class WeeksDocument(PageDocument):
    """
    The coming weeks and the goals in them.
    """

    made_at: AwareDatetime
    """
    When it was made.
    """

    first_day: Annotated[PageDay, Field(alias="from")]
    """
    The first day it shows.
    """

    weeks: tuple[PlannedWeek, ...]
    """
    Each week.
    """

    goals: tuple[PlannedGoal, ...]
    """
    Each goal.
    """

    note: str
    """
    What the plan rests on.
    """

    paces: tuple[ShownPace, ...] = ()
    """
    How fast each area goes.
    """

    pace_of_all_areas: Annotated[ShownPace | None, UNSET_LEFT_OUT] = None
    """
    How fast all of them go together.
    """


# %% weekly findings, needs and settings


class WeeklyFindingDocument(PageDocument):
    """
    Something seen in how the owner works.
    """

    week: PageDay
    """
    The Monday of the week it is shown in first.
    """

    order: int
    """
    Its place among the week's.
    """

    title: str
    """
    The finding in a few words.
    """

    text: str
    """
    The finding.
    """

    evidence: str
    """
    What it was seen in.
    """

    basis: str
    """
    How it was seen, ``measured`` or ``observed``.
    """

    confidence: str
    """
    How sure it is.
    """

    try_this: str
    """
    What to try.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    The work to try it on.
    """


class NeedCountDocument(PageDocument):
    """
    How often one problem was met.
    """

    order: int
    """
    Its place, the one that stopped work on most days first.
    """

    title: str
    """
    The problem.
    """

    source: NeedSource
    """
    Where it was counted.
    """

    days: int
    """
    On how many days it was met.
    """

    stopped: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    On how many of them it stopped the work, ``None`` when the source does not say.
    """

    helped: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    On how many a solution would have helped, ``None`` when the source does not say.
    """

    named_solution: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    How often a solution was named, which counts for no solution; ``None`` when the
    source does not say.
    """

    first_at: Annotated[PageDay | None, UNSET_LEFT_OUT] = None
    """
    The first of these days, ``None`` when the source does not say.
    """

    last_at: Annotated[PageDay | None, UNSET_LEFT_OUT] = None
    """
    The last of them, ``None`` when the source does not say.
    """

    words_shown: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the owner last wrote of it.
    """

    open_work: Annotated[
        tuple[NamedWork, ...], Field(exclude_if=lambda works: not works)
    ] = ()
    """
    The open work judged to solve it.
    """


class OfferedValue(PageDocument):
    """
    One value of a setting.
    """

    value: Any
    """
    The value.
    """

    text: str
    """
    What it means.
    """

    recommended: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether it is the one recommended.
    """


class SettingDocument(PageDocument):
    """
    One setting and the value that holds.
    """

    order: int
    """
    Its place among the settings.
    """

    title: str
    """
    The rule, as a question.
    """

    text: str
    """
    What the value changes.
    """

    value: Any
    """
    The value that holds.
    """

    options: tuple[OfferedValue, ...]
    """
    What may be chosen.
    """

    confirmed: bool
    """
    Whether the owner chose it.
    """
