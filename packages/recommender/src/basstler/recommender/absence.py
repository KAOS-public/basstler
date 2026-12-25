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

    ASKED_ABOUT = "you put it off several times and are asked whether you still want it"
    """
    It stays away until the question is answered.
    """

    DONE = "you said that you did it"
    """
    Work a plan or an issue still holds after some days comes back.
    """

    WAITS_FOR_OWNER = "it waits until you did something else first"
    """
    Extra work that is still open unblocks it.
    """

    LAPSED = "the last day it made sense is over"
    """
    Extra work past its last day.
    """

    @property
    def is_over(self) -> bool:
        """
        Whether no deadline matters any more.
        """
        return self in (AbsenceReason.DONE, AbsenceReason.LAPSED)
