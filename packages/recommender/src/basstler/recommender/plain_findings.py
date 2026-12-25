"""
What a day's list found, as its owner reads it on their page: short, without the names of
files and fields.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import singledispatchmethod

from krrood.exceptions import DataclassException

from basstler.recommender.exceptions import (
    DatedWorkNotListed,
    DatedWorkNotReady,
    DeadlinePassed,
    GoalFinding,
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPaceNotKnown,
    GoalPiecesNotFound,
    GoalWaitsForOtherWork,
    IdeasFillDay,
    LeastShareMissedLastWeek,
    LeastShareNotServed,
    LeastShareOutOfReach,
    MissesLeastShare,
    NoWorkLogged,
    OnlyCappedAreasReady,
    ScopeNotApplied,
    SettingFitsNoTarget,
    TaskExceedsMostShare,
    TooLittleWriting,
    WeekBelowPlan,
    WorkLogOutdated,
    WorkWithoutFocusArea,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.page_documents import PlainFinding
from basstler.recommender.page_words import AreaWords
from basstler.recommender.wording import CountedNoun, FullDay, PlainDay

LOG_BY_BUTTON = "Press \u201cI did it\u201d under each entry you finish."
"""
How the owner keeps the week's points right.
"""

URGENCY: tuple[type[DataclassException], ...] = (
    DeadlinePassed,
    GoalNoLongerFits,
    DatedWorkNotListed,
    DatedWorkNotReady,
    IdeasFillDay,
    GoalWaitsForOtherWork,
    GoalFitsPlannedPaceOnly,
    GoalPaceNotKnown,
    GoalPiecesNotFound,
    LeastShareOutOfReach,
    LeastShareNotServed,
    OnlyCappedAreasReady,
    SettingFitsNoTarget,
    ScopeNotApplied,
    TooLittleWriting,
    NoWorkLogged,
    WorkLogOutdated,
    TaskExceedsMostShare,
    WorkWithoutFocusArea,
    LeastShareMissedLastWeek,
    WeekBelowPlan,
)
"""
The findings that have plain words, the most urgent first.
"""


@dataclass(frozen=True, kw_only=True)
class FindingWords:
    """
    Words findings for the owner's page.
    """

    areas: AreaWords
    """
    The page's words for the areas.
    """

    def in_order_of_urgency(
        self, *, findings: Iterable[DataclassException]
    ) -> tuple[PlainFinding, ...]:
        """
        :param findings: What a list found.
        :return: Those the owner can do something about on the page, the most urgent
            first; the others are about the files a list is made from.
            Of those about something aimed at, only the first.
        """
        worded = [finding for finding in findings if type(finding) in URGENCY]
        worded.sort(key=lambda finding: URGENCY.index(type(finding)))
        about_aims = [finding for finding in worded if isinstance(finding, GoalFinding)]
        return tuple(
            self.words_of(finding)
            for finding in worded
            if finding not in about_aims[1:]
        )

    # %% each kind

    @singledispatchmethod
    def words_of(self, finding: DataclassException) -> PlainFinding:
        """
        :param finding: A finding of one of the kinds of :data:`URGENCY`.
        :return: The finding in plain words.
        """
        raise NotImplementedError(type(finding))

    @words_of.register
    def _(self, finding: DeadlinePassed) -> PlainFinding:
        """
        A day that is over.
        """
        return PlainFinding(
            text=f"\u201c{finding.title}\u201d {finding.plain_due_text}.",
            fix="Do it now, or say under it that it no longer belongs here.",
        )

    @words_of.register
    def _(self, finding: DatedWorkNotListed) -> PlainFinding:
        """
        Dated work the list has no place for.
        """
        return PlainFinding(
            text=(
                f"\u201c{finding.title}\u201d {finding.plain_due_text}, and it is not on "
                f"the list: {finding.reason}."
            )
        )

    @words_of.register
    def _(self, finding: DatedWorkNotReady) -> PlainFinding:
        """
        Dated work something else has to come before.
        """
        return PlainFinding(
            text=(
                f"Work with a date cannot start yet: {finding.work_name} "
                f"{finding.plain_due_text}."
            ),
            fix="First do what it waits for.",
        )

    @words_of.register
    def _(self, finding: GoalNoLongerFits) -> PlainFinding:
        """
        More to do than there is time for.
        """
        return PlainFinding(
            text=(
                f"\u201c{finding.title}\u201d no longer fits before "
                f"{FullDay(day=finding.deadline).text}: {finding.standing_text}."
            ),
            fix="Take work out of it, or move its last day.",
        )

    @words_of.register
    def _(self, finding: GoalFitsPlannedPaceOnly) -> PlainFinding:
        """
        A goal the last weeks were too slow for.
        """
        return PlainFinding(
            text=(
                f"\u201c{finding.title}\u201d is ready before "
                f"{FullDay(day=finding.deadline).text} only if you go faster than lately: "
                f"{finding.standing_text}."
            ),
            fix="Give it more of the coming weeks, or take work out of it.",
        )

    @words_of.register
    def _(self, finding: GoalPaceNotKnown) -> PlainFinding:
        """
        A goal of an area that finished too little lately to say.
        """
        return PlainFinding(
            text=(
                f"Nobody knows whether \u201c{finding.title}\u201d is ready before "
                f"{FullDay(day=finding.deadline).text}: {finding.standing_text}."
            )
        )

    @words_of.register
    def _(self, finding: GoalWaitsForOtherWork) -> PlainFinding:
        """
        A goal nothing can be done for today.
        """
        return PlainFinding(
            text=f"No step of \u201c{finding.title}\u201d can be done today."
        )

    @words_of.register
    def _(self, finding: GoalPiecesNotFound) -> PlainFinding:
        """
        A goal that may be larger than it looks.
        """
        pieces = CountedNoun(count=finding.piece_count, singular="piece").text
        return PlainFinding(
            text=f"{pieces} of \u201c{finding.title}\u201d could not be found."
        )

    @words_of.register
    def _(self, finding: IdeasFillDay) -> PlainFinding:
        """
        A day of new ideas.
        """
        return PlainFinding(
            text=(
                "Nothing you aim at and nothing you began can be done today, so the list "
                "holds new ideas."
            ),
            fix="Give one of them a result and a day.",
        )

    @words_of.register
    def _(self, finding: LeastShareOutOfReach) -> PlainFinding:
        """
        Too little to do for an area.
        """
        return PlainFinding(
            text=(
                f"{self._word_of(finding=finding)} still needs "
                f"{finding.missing_points:g} points this week, and only "
                f"{finding.ready_points:g} are ready to be done."
            ),
            fix="Prepare more work for it.",
        )

    @words_of.register
    def _(self, finding: LeastShareNotServed) -> PlainFinding:
        """
        Too little listed for an area.
        """
        return PlainFinding(
            text=(
                f"{self._word_of(finding=finding)} still needs "
                f"{finding.missing_points:g} points this week, and today's list gives it "
                f"{finding.listed_points:g}: {finding.reason}."
            )
        )

    @words_of.register
    def _(self, finding: OnlyCappedAreasReady) -> PlainFinding:
        """
        Nothing left but what has its most.
        """
        words = ", ".join(
            self.areas.word_of(area_name=name) for name in finding.focus_area_names
        )
        return PlainFinding(
            text=(
                "The day has room left, but all other ready work belongs to an area "
                f"that has its most for this week: {words}."
            ),
            fix="Prepare other work, or stop for today.",
        )

    @words_of.register
    def _(self, finding: SettingFitsNoTarget) -> PlainFinding:
        """
        A share nothing takes.
        """
        return self._words_of_setting_without_effect(setting_name=finding.setting_name)

    @words_of.register
    def _(self, finding: ScopeNotApplied) -> PlainFinding:
        """
        A scope nothing can follow.
        """
        return self._words_of_setting_without_effect(setting_name=finding.setting_name)

    @words_of.register
    def _(self, finding: TooLittleWriting) -> PlainFinding:
        """
        A week of building.
        """
        return PlainFinding(
            text=(
                f"Only {finding.counting_points:g} of this week's "
                f"{finding.all_points:g} points for your PhD are reading, "
                "writing or experiments."
            )
        )

    @words_of.register
    def _(self, finding: NoWorkLogged) -> PlainFinding:
        """
        Shares that count from nothing.
        """
        return PlainFinding(
            text="No finished work is known yet, so this week's points start at zero.",
            fix=LOG_BY_BUTTON,
        )

    @words_of.register
    def _(self, finding: WorkLogOutdated) -> PlainFinding:
        """
        Shares that may miss work.
        """
        last_day = PlainDay(named_day=finding.last_day, day=finding.day).text
        return PlainFinding(
            text=(
                f"The last finished work known is of {last_day}, so this week's points "
                "may miss some."
            ),
            fix=LOG_BY_BUTTON,
        )

    @words_of.register
    def _(self, finding: TaskExceedsMostShare) -> PlainFinding:
        """
        Work no week has room for.
        """
        return PlainFinding(
            text=(
                f"\u201c{finding.title}\u201d counts {finding.points:g} points, more than "
                f"the {finding.most_points:g} its area may take in a week, so it is "
                "never listed."
            ),
            fix="Split it.",
        )

    @words_of.register
    def _(self, finding: WorkWithoutFocusArea) -> PlainFinding:
        """
        Work of no area.
        """
        pieces = CountedNoun(count=finding.task_count, singular="piece").text
        is_one = finding.task_count == 1
        return PlainFinding(
            text=(
                f"{pieces} of work {'has' if is_one else 'have'} no known area, so no "
                f"share counts {'it' if is_one else 'them'}."
            )
        )

    @words_of.register
    def _(self, finding: LeastShareMissedLastWeek) -> PlainFinding:
        """
        An area that got too little.
        """
        return PlainFinding(
            text=(
                f"Last week {self._word_of(finding=finding)} had "
                f"{finding.done_points:g} of the {finding.least_points:g} points it "
                "should have at least."
            )
        )

    @words_of.register
    def _(self, finding: WeekBelowPlan) -> PlainFinding:
        """
        A week that held less.
        """
        done_points = sum(finding.points_by_area.values())
        return PlainFinding(
            text=(
                f"Last week {done_points:g} of {finding.planned_points:g} planned "
                "points were done."
            )
        )

    @staticmethod
    def _words_of_setting_without_effect(*, setting_name: str) -> PlainFinding:
        """
        :param setting_name: A setting, as its file names it.
        :return: That it changes nothing.
        """
        [title] = [
            kind.title
            for kind in OwnerSettings.every_kind
            if kind.known_identifier == setting_name
        ]
        return PlainFinding(
            text=(
                f"Your answer to \u201c{title}\u201d changes nothing yet, because the "
                "list cannot tell which work it is about."
            )
        )

    def _word_of(self, *, finding: MissesLeastShare) -> str:
        """
        :param finding: A finding about an area.
        :return: The page's word for the area.
        """
        return self.areas.word_of(area_name=finding.focus_area_name)
