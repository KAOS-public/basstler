"""
What a habit found in the past of the owner's work is, whichever one it is.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from basstler.recommender.work_findings import FindingBasis, WorkFinding
from basstler.recommender.work_past import WorkPast


@dataclass(frozen=True, kw_only=True)
class CalendarWeek:
    """
    A week, from Monday to Sunday.
    """

    monday: date
    """
    Its first day.
    """

    @classmethod
    def holding(cls, *, moment: datetime) -> CalendarWeek:
        """
        :param moment: A moment.
        :return: The week it is in.
        """
        day = moment.date()
        return cls(monday=day - timedelta(days=day.weekday()))

    @property
    def following(self) -> CalendarWeek:
        """
        The week after it.
        """
        return CalendarWeek(monday=self.monday + timedelta(weeks=1))


@dataclass(frozen=True, kw_only=True)
class WorkHabit(ABC):
    """
    One pattern looked for in the past.
    """

    past: WorkPast
    """
    The past.
    """

    least_measured_count: int = 20
    """
    How many cases a finding needs to count as measured.
    """

    @abstractmethod
    def finding(self) -> WorkFinding | None:
        """
        :return: The pattern told with its cases, ``None`` when the past does not show
            it.
        """

    @property
    def monday(self) -> date:
        """
        The first day of the week the past is looked at in.
        """
        return CalendarWeek.holding(moment=self.past.looked_at).monday

    @property
    def full_weeks(self) -> tuple[CalendarWeek, ...]:
        """
        Every week that lies whole between the first thing written down and the look.
        """
        week = CalendarWeek.holding(moment=self.past.record_start).following
        weeks = []
        while week.monday < self.monday:
            weeks.append(week)
            week = week.following
        return tuple(weeks)

    def basis_of(self, *, case_count: int) -> FindingBasis:
        """
        :param case_count: How many cases a finding rests on.
        :return: How it may be called.
        """
        is_measured = case_count >= self.least_measured_count
        return FindingBasis.MEASURED if is_measured else FindingBasis.OBSERVED
