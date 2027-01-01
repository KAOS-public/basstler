"""
Asking once a day for the owner's day, so that nobody has to press Refresh for it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_site import DailyRequest, DailyRequestCheck
from basstler.plan_site.morning_settings import MorningSettings
from basstler.plan_site.private_day.owner_policy import OwnerPolicy
from basstler.plan_site.private_day.private_place import PrivateDayFolder


@dataclass(kw_only=True)
class OwnerDayRequest(DailyRequest):
    """
    Asks for the owner's day while the one their folder holds is not today's.
    """

    place: PrivateDayFolder
    """
    The owner's private folder.
    """

    selection: RepositorySelection
    """
    The repositories, with the registry that may hold the policy.
    """

    asked_on: date | None = field(default=None, init=False)
    """
    The owner's day a build was last asked for on, ``None`` before the first time.
    """

    retry_after: timedelta = timedelta(minutes=5)
    """
    How long after :attr:`unknown_at` the day is due again.
    """

    unknown_at: datetime | None = field(default=None, init=False)
    """
    When the last :meth:`check` failed or the day could not be made for lack of a
    connection, ``None`` when neither did.
    """

    def is_due(self, *, now: datetime) -> bool:
        today = self._day_at(now=now)
        if self.asked_on == today:
            return False
        if self.unknown_at is not None and now - self.unknown_at < self.retry_after:
            return False
        if self.selection.registry is None and not self._policy.own_file.exists():
            return False
        return not self.is_answered(now=now)

    def is_answered(self, *, now: datetime) -> bool:
        kept = self.place.read_day()
        return kept is not None and kept.day == self._day_at(now=now)

    def note_asked(self, *, now: datetime) -> None:
        self.asked_on = self._day_at(now=now)

    def note_no_connection(self, *, now: datetime) -> None:
        self.asked_on = None
        self.unknown_at = now

    def check(self, *, now: datetime) -> DailyRequestCheck:
        self.unknown_at = None
        if self._policy.own_file.exists():
            return DailyRequestCheck(is_possible=True)
        reading = self.selection.read_policy_file()
        if reading.problem is None:
            return DailyRequestCheck(is_possible=reading.text is not None)
        self.unknown_at = now
        return DailyRequestCheck(is_possible=False, problem=str(reading.problem))

    @property
    def _policy(self) -> OwnerPolicy:
        """
        What the day is ordered by.
        """
        return OwnerPolicy(
            private_folder=self.place.private_folder, selection=self.selection
        )

    def _day_at(self, *, now: datetime) -> date:
        """
        :param now: A moment.
        :return: The owner's day then, by this computer's time zone where the settings
            are broken, which the build then says.
        """
        settings = MorningSettings.read_if_valid(folder=self.place.private_folder)
        return now.astimezone(settings and settings.time_zone).date()
