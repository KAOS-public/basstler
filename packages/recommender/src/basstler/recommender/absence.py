"""
Why ready work stays off a day's list although nobody corrected it away.
"""

from __future__ import annotations

from enum import StrEnum


class AbsenceReason(StrEnum):
    """
    What keeps work the owner could take up off the list for now.
    """

    PUT_OFF = "you put it off"
    """
    It comes back on the day its snooze ends.
    """

    PUT_OFF_FOR_GOOD = "you never want to see it"
    """
    It was put off without a day to come back on.
    """

    WAITS_FOR_OTHER_WORK = "you put it off until something else is over"
    """
    It comes back once that was read, or the owner says so.
    """

    NOT_NEEDED = "you said that your work goes on without it"
    """
    It comes back when something new speaks for it.
    """

    ASKED_ABOUT = "you put it off several times and are asked whether you still want it"
    """
    It stays away until the question is answered.
    """

    MAY_BE_FINISHED = "it may be finished, so you are asked first"
    """
    It comes back when the owner says that it is still open, or gives no answer for some
    days.
    """

    DONE = "you said that you did it"
    """
    Work a plan or an issue still holds after some days comes back.
    """

    STEP_DONE = "you did your part of it"
    """
    The work goes on, and the same step comes back after some days, a review that was
    sent once there is a newer commit.
    """

    COLLEAGUES_TURN = "it waits for a colleague"
    """
    It comes back once they said something, or nothing waits for them any more.
    """

    WAITS_FOR_OWNER = "it waits until you did something else first"
    """
    Extra work that is still open unblocks it.
    """

    BLOCKED = "its plan says that something blocks it"
    """
    It comes back when its plan says so no more.
    """

    LAPSED = "the last day it made sense is over"
    """
    Extra work past its last day.
    """

    CLOSED_WITH_VERDICT = "closed by you with a verdict"
    """
    It never comes back.
    """

    GOAL_UNDECIDED = "you have not decided yet whether its goal goes on"
    """
    It comes back when the goal is active.
    """

    HELD = "it is held until something is decided that another page follows"
    """
    It comes back once :class:`~basstler.recommender.held_work.HeldWorks` holds it no
    more.
    """

    COMES_BEFORE_LATER_WORK = "the work that needs it is not next yet"
    """
    Something to read, offered once the work it is for can begin.
    """

    NOTHING_NEEDS_IT = "no work needs it yet"
    """
    Something to read for no open work.
    """

    SUMMARY_IS_MISSING = "its summary is still being made"
    """
    Something to read whose summary the owner would read first.
    """

    KEPT_AS_MATERIAL = "it is kept for the thesis or the next paper"
    """
    Something to write that goes into no paper or thesis under way.
    """

    GOAL_DROPPED = "you dropped its goal"
    """
    It comes back when another goal or a commitment aims it.
    """

    @property
    def is_over(self) -> bool:
        """
        Whether no deadline matters any more.
        """
        return self in (
            AbsenceReason.DONE,
            AbsenceReason.LAPSED,
            AbsenceReason.CLOSED_WITH_VERDICT,
            AbsenceReason.GOAL_DROPPED,
        )
