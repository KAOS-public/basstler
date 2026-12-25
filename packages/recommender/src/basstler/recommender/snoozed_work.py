"""
The work the owner put off, which stays off the list until a day of their choice.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import ConfigDict

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import HasPageAnswer
from basstler.recommender.priority_policy import UNSET_LEFT_OUT
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)

# %% one piece of work


class SnoozedWork(HasWorkReference, HasPageAnswer):
    """
    One time a piece of work was put off.
    """

    until: Annotated[date | None, CalendarDayText()]
    """
    The first day it may be listed again, ``None`` for never.
    """

    reason: str
    """
    Why it was put off, in the owner's words where they gave any.
    """

    put_off_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day it was put off, ``None`` when nothing says.
    """

    def holds_on(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether the work stays off that day's list.
        """
        return self.until is None or day < self.until


# %% the file


class SnoozedWorks(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SNOOZED.name)
):
    """
    Every time work was put off, past ones included.
    """

    works: tuple[SnoozedWork, ...] = ()
    """
    Each of them, a piece of work as often as it was put off.
    """

    def last_about(self, *, work_name: str) -> SnoozedWork | None:
        """
        :param work_name: The :attr:`~HasWorkReference.work_name` of a piece of work.
        :return: The last time it was put off, ``None`` when it never was.
        """
        return next(
            (
                snoozed
                for snoozed in reversed(self.works)
                if snoozed.work_name == work_name
            ),
            None,
        )

    def count_days_put_off(self, *, work_name: str, after: date | None) -> int:
        """
        :param work_name: The :attr:`~HasWorkReference.work_name` of a piece of work.
        :param after: The day the owner last said they want it, ``None`` when they never
            did.
        :return: On how many days since then they put it off.
        """
        return len(
            {
                snoozed.put_off_on
                for snoozed in self.works
                if snoozed.work_name == work_name
                and snoozed.put_off_on is not None
                and (after is None or snoozed.put_off_on > after)
            }
        )
