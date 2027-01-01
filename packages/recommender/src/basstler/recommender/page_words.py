"""
The words the owner's page uses for the policy's areas, for what a list leaves out and
for why new work is not judged.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.recommender.absence import AbsenceReason
from basstler.recommender.day_plan import HiddenReason, LeftOutReason
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import BenefitSize, SetAsideReason
from basstler.recommender.session_judgements import NoAnswerReason
from basstler.recommender.work_task import WaitingReason

# %% areas

PHD_WORD = "PhD"
"""
What the page calls the one area with a least share.
"""

OWN_TOOLS_WORD = "own tools"
"""
What the page calls the one area with a most share.
"""


@dataclass(frozen=True, kw_only=True)
class AreaWords:
    """
    The page's word for each focus area.
    """

    policy: PriorityPolicy
    """
    The policy declaring the areas.
    """

    @property
    def word_by_area_name(self) -> dict[str, str]:
        """
        Each area's word, its own name where the page has no other.
        """
        words = {name: name for name in self.policy.focus_area_names}
        for target, word in (
            (self.policy.leading_target, PHD_WORD),
            (self.policy.capped_target, OWN_TOOLS_WORD),
        ):
            if target is not None:
                words[target.focus_area_name] = word
        return words

    def word_of(self, *, area_name: str | None) -> str:
        """
        :param area_name: An area, ``None`` for work serving none.
        :return: The page's word for it.
        """
        return self.word_by_area_name.get(area_name, "no area")

    def area_named(self, *, word: str | None) -> str | None:
        """
        :param word: A word of the page, whichever letter case it is written in.
        :return: The area it means, ``None`` when it means none.
        """
        if word is None:
            return None
        area_by_word = {
            known.casefold(): name
            for name, area_word in self.word_by_area_name.items()
            for known in (name, area_word)
        }
        return area_by_word.get(word.casefold())


# %% whom work helps

PLAIN_SIZES: dict[BenefitSize, str] = {
    BenefitSize.LOT: "a lot",
    BenefitSize.SOME: "somewhat",
    BenefitSize.LITTLE: "a little",
    BenefitSize.NONE: "not at all",
}
"""
How a sentence says how much work helps.
"""

# %% why new work is not judged

WORDS_BY_NO_ANSWER_REASON: dict[NoAnswerReason, str] = {
    NoAnswerReason.NO_PROGRAM: "the program claude was not found",
    NoAnswerReason.TOO_SLOW: "claude took too long to answer",
    NoAnswerReason.REFUSED: "claude ended with an error",
    NoAnswerReason.UNREADABLE: "claude gave no usable answer",
}
"""
How a sentence says why a session judged nothing.
"""

# %% what a list leaves out

WORDS_BY_LEFT_OUT_REASON: dict[LeftOutReason, str] = {
    SetAsideReason.NOT_MINE: "not yours to do",
    SetAsideReason.DEFERRED: "kept for later",
    SetAsideReason.DONE_ELSEWHERE: "finished elsewhere",
    SetAsideReason.SUPERSEDED: "replaced by other work",
    SetAsideReason.HANDED_OVER: "handed over to someone else",
    SetAsideReason.FINISHED: "finished",
    WaitingReason.CHECKS_RUNNING: "waiting for automatic checks",
    WaitingReason.REVIEW: "waiting for someone's review",
    WaitingReason.STACKED: "waiting for another change to land first",
    WaitingReason.UPSTREAM_UNREAD: "maybe under review somewhere that was not read",
    WaitingReason.EXPERIMENT: "kept open until an experiment has its result",
    WaitingReason.ASSIGNEE: "assigned to someone else",
    WaitingReason.HANDED_OVER: "waiting for work someone else does",
    WaitingReason.BLOCKER: "held up by something else",
    AbsenceReason.PUT_OFF: "put off by you",
    AbsenceReason.PUT_OFF_FOR_GOOD: "put off by you for good",
    AbsenceReason.WAITS_FOR_OTHER_WORK: "put off by you until something else is over",
    AbsenceReason.NOT_NEEDED: "not needed, as you said",
    AbsenceReason.ASKED_ABOUT: "put off so often that you are asked about it",
    AbsenceReason.MAY_BE_FINISHED: "maybe finished, so you are asked first",
    AbsenceReason.DONE: "done, as you said",
    AbsenceReason.STEP_DONE: "with your part done in the last days",
    AbsenceReason.COLLEAGUES_TURN: "waiting for a colleague",
    AbsenceReason.WAITS_FOR_OWNER: "waiting for something else you do first",
    AbsenceReason.BLOCKED: "blocked, as their plans say",
    AbsenceReason.LAPSED: "past the last day of any use",
    AbsenceReason.CLOSED_WITH_VERDICT: "closed by you with what you learned",
    AbsenceReason.GOAL_UNDECIDED: "kept until you decide about a goal",
    AbsenceReason.HELD: "held until something is decided that another page follows",
    AbsenceReason.COMES_BEFORE_LATER_WORK: "to read just before the work they are for",
    AbsenceReason.NOTHING_NEEDS_IT: "to read, but needed by no work yet",
    AbsenceReason.SUMMARY_IS_MISSING: "to read, with a summary still being made",
    AbsenceReason.KEPT_AS_MATERIAL: "kept for the thesis or the next paper",
    AbsenceReason.GOAL_DROPPED: "part of a goal you dropped",
    HiddenReason.TRACKS_PLAN: "only announcing changes to a plan",
    HiddenReason.BENEFIT_UNKNOWN: "of unknown use, asked about one a day",
    HiddenReason.AREA_AT_MOST_SHARE: "in an area that has its most for this week",
    HiddenReason.IDEA_KEPT: "kept as a new idea until you bring something to an end",
    HiddenReason.HELPS_NOBODY: "free to start, but judged to help nobody",
    HiddenReason.RESTS: "resting for a week, after you passed them over three times",
}
"""
What stands after the number of pieces left out for each reason, but for
:attr:`~HiddenReason.RANKED_LOWER`, which the page counts itself as not shown today.
"""
