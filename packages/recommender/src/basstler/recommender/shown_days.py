"""
What the page showed the owner day by day, and what rests because they passed it over.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cached_property
from typing import Annotated

from pydantic import AfterValidator, ConfigDict

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import NamedPolicyEntry
from basstler.recommender.private_inputs import CalendarDayText, PrivateInputs
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText

# %% a rest


@dataclass(frozen=True, kw_only=True)
class Rest:
    """
    A time something is not shown because the owner passed it over again and again.
    """

    shown_day_count: int
    """
    On how many working days it was shown before.
    """

    last_day: date
    """
    The last day it is not shown.
    """

    def holds_on(self, *, day: date) -> bool:
        """
        :param day: A day after the rest began.
        :return: Whether it still rests then.
        """
        return day <= self.last_day


@dataclass(frozen=True, kw_only=True)
class RestRule:
    """
    When something shown without any answer rests, and for how long.
    """

    rhythm: WeeklyRhythm = WeeklyRhythm()
    """
    Which days the owner works on.
    """

    most_days_shown: int = 3
    """
    On how many working days it is shown before it rests.
    """

    rest_day_count: int = 7
    """
    How many days it rests.
    """

    def last_rest(
        self, *, shown_on: Iterable[date], last_sign: date | None
    ) -> Rest | None:
        """
        :param shown_on: The days something was shown.
        :param last_sign: The last day the owner answered or worked on it, ``None`` when
            they never did.
        :return: The last rest begun since then, over or not, ``None`` without any.
        """
        rest = None
        days_shown = 0
        for day in sorted(shown_on):
            is_counted = (
                self.rhythm.is_working_day(day=day)
                and (last_sign is None or day > last_sign)
                and (rest is None or not rest.holds_on(day=day))
            )
            if not is_counted:
                continue
            days_shown += 1
            if days_shown == self.most_days_shown:
                rest = Rest(
                    shown_day_count=days_shown,
                    last_day=day + timedelta(days=self.rest_day_count),
                )
                days_shown = 0
        return rest


# %% one day


class ShownDay(NamedPolicyEntry):
    """
    What the page showed on one day.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day.
    """

    works: tuple[WorkNamedInFile, ...] = ()
    """
    The work of its list, asked about or to be done.
    """

    questions: tuple[str, ...] = ()
    """
    The name of each question, the same on every day it is asked.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.day.isoformat()


# %% the file


class ShownDays(PrivateInputs, config=ConfigDict(title=PrivateInputFile.SHOWN.name)):
    """
    Every day the page was made for.
    """

    days: Annotated[
        tuple[ShownDay, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them, the earliest first.
    """

    def with_day(self, *, shown: ShownDay) -> ShownDays:
        """
        :param shown: What the page shows on a day.
        :return: The days with it, in place of what was made for that day before.
        """
        others = (day for day in self.days if day.day != shown.day)
        return replace(
            self, days=tuple(sorted((*others, shown), key=lambda day: day.day))
        )

    @cached_property
    def _days_by_work_name(self) -> dict[str, tuple[date, ...]]:
        """
        The days each piece of work was on the list, by its name in lower case.
        """
        days: defaultdict[str, tuple[date, ...]] = defaultdict(tuple)
        for shown in self.days:
            for work in shown.works:
                name = WorkReferenceText().caseless_name_of(reference=work)
                days[name] += (shown.day,)
        return dict(days)

    def days_of_work(self, *, work_name: str, before: date) -> tuple[date, ...]:
        """
        :param work_name: A piece of work, its name in lower case.
        :param before: The day a list is made for.
        :return: The earlier days the list held it.
        """
        return tuple(
            day for day in self._days_by_work_name.get(work_name, ()) if day < before
        )

    def days_of_question(self, *, name: str, before: date) -> tuple[date, ...]:
        """
        :param name: The name of a question.
        :param before: The day the page is made for.
        :return: The earlier days it was asked.
        """
        return tuple(
            shown.day
            for shown in self.days
            if shown.day < before and name in shown.questions
        )
