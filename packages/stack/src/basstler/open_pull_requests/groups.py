"""
The groups open pull requests are sorted into, each with the one thing to do about all
of its members.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from basstler.github.web_url import HasWebUrl
from basstler.json_model import ValidatedJSONModel

# %% the groups


class AnswerCount(StrEnum):
    """
    How many answers a group needs from the owner of the pull requests.
    """

    NONE = "no answer"
    """
    Sessions do the work, or it settles itself.
    """

    ONE_FOR_ALL = "one answer for all"
    """
    One yes settles every member.
    """

    ONE_EACH = "one answer each"
    """
    Every member is a question of its own.
    """


class PileGroup(StrEnum):
    """
    What is to be done about an open pull request, by the word the data names it with.
    """

    ALREADY_THERE = "already there"
    """
    The default branch or another open pull request holds everything it changes.
    """

    READY = "ready"
    """
    It merges cleanly, its checks passed, and it can be read in one sitting.
    """

    SESSION_CAN_FINISH = "session can finish"
    """
    What is left is work no decision is needed for.
    """

    WAITS = "waits"
    """
    It builds on another open pull request.
    """

    TOO_LARGE = "too large"
    """
    It is too long to be read in one sitting.
    """

    OVERTAKEN = "overtaken"
    """
    It conflicts in much of what it changes.
    """

    NEVER_MERGES = "never merges"
    """
    Its own description says it is not to be merged.
    """

    @property
    def answers(self) -> AnswerCount:
        """
        How many answers its members need.
        """
        match self:
            case PileGroup.ALREADY_THERE | PileGroup.READY:
                return AnswerCount.ONE_FOR_ALL
            case PileGroup.SESSION_CAN_FINISH | PileGroup.WAITS:
                return AnswerCount.NONE
        return AnswerCount.ONE_EACH

    @property
    def action(self) -> str:
        """
        The one thing to do about all its members, as an instruction.
        """
        match self:
            case PileGroup.ALREADY_THERE:
                return "Close them"
            case PileGroup.READY:
                return "Land them as one tested batch"
            case PileGroup.SESSION_CAN_FINISH:
                return "Let sessions finish them"
            case PileGroup.WAITS:
                return "Leave them"
            case PileGroup.TOO_LARGE:
                return "Split each"
            case PileGroup.OVERTAKEN:
                return "Rebuild or drop each"
            case PileGroup.NEVER_MERGES:
                return "Decide each experiment"

    @property
    def reason(self) -> str:
        """
        Why that is the thing to do, as a sentence.
        """
        match self:
            case PileGroup.ALREADY_THERE:
                return (
                    "Everything they change is on the default branch or in the pull "
                    "request named."
                )
            case PileGroup.READY:
                return (
                    "Each merges cleanly, its checks passed, and it can be read in one "
                    "sitting."
                )
            case PileGroup.SESSION_CAN_FINISH:
                return (
                    "Their checks have to run or be repaired, or a small conflict "
                    "resolved. Nothing has to be decided."
                )
            case PileGroup.WAITS:
                return "Each builds on another one here and moves when that one does."
            case PileGroup.TOO_LARGE:
                return "Each is too long to read in one sitting. Its entry shows where to cut."
            case PileGroup.OVERTAKEN:
                return (
                    "What landed since changed much of the same code. Is each still "
                    "wanted?"
                )
            case PileGroup.NEVER_MERGES:
                return (
                    "Their own description says they never merge. Carry the result "
                    "over, or close them?"
                )


# %% one pull request in its group


@dataclass(frozen=True, kw_only=True)
class Finding:
    """
    The group a rule puts a pull request into, and why.
    """

    group: PileGroup
    """
    The group.
    """

    evidence: tuple[str, ...]
    """
    What was found, a sentence each, the decisive one first.
    """


class SortedPullRequest(HasWebUrl, ValidatedJSONModel):
    """
    One open pull request in its group.
    """

    number: int
    """
    Its number.
    """

    title: str
    """
    Its title.
    """

    created_at: datetime
    """
    When it was opened.
    """

    head_commit: str
    """
    The commit its branch was at when it was sorted.
    """

    line_count: int
    """
    How many lines it changes beside what it builds on.
    """

    group: PileGroup
    """
    The group.
    """

    evidence: tuple[str, ...]
    """
    What was found, a sentence each, the decisive one first.
    """

    waits_for: tuple[int, ...] = ()
    """
    The numbers of the open pull requests that have to land before it, the nearest
    first.
    """
