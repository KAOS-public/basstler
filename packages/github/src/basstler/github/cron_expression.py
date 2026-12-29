"""
The repeating schedule GitHub Actions starts a workflow on.
"""

from __future__ import annotations

from dataclasses import astuple, dataclass, fields

from basstler.github.exceptions import InvalidCronExpression
from basstler.regular_expression import CharacterRange, CharacterSet

# %% the expression


@dataclass(frozen=True, kw_only=True)
class CronExpression:
    """
    A repeating schedule, such as hourly on weekday mornings: a workflow starts at
    *every* minute, in UTC, that all five fields match.

    >>> weekday_mornings = CronExpression.parse(text="17 7-9 * * 1-5")
    >>> weekday_mornings.hour, weekday_mornings.day_of_week
    ('7-9', '1-5')
    """

    minute: str
    """
    The minutes of the hour, from 0 to 59.
    """

    hour: str
    """
    The hours of the day, from 0 to 23.
    """

    day_of_month: str
    """
    The days of the month, from 1 to 31.
    """

    month: str
    """
    The months, from 1 to 12 or ``JAN`` to ``DEC``.
    """

    day_of_week: str
    """
    The days of the week, from 0 for Sunday to 6, or ``SUN`` to ``SAT``.
    """

    @classmethod
    def parse(cls, *, text: str) -> CronExpression:
        """
        :param text: The five fields, separated by spaces.
        :return: The schedule they describe.
        :raises InvalidCronExpression: If *text* is not five fields of the characters
            a field may hold.
        """
        allowed_field = (
            CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "*,-/")
            .one_or_more()
            .compiled()
        )
        parts = text.split()
        if len(parts) != len(fields(cls)) or not all(
            allowed_field.fullmatch(part) for part in parts
        ):
            raise InvalidCronExpression(text=text)
        minute, hour, day_of_month, month, day_of_week = parts
        return cls(
            minute=minute,
            hour=hour,
            day_of_month=day_of_month,
            month=month,
            day_of_week=day_of_week,
        )

    def __str__(self) -> str:
        """
        :return: The expression as a workflow's ``cron`` entry holds it.
        """
        return " ".join(astuple(self))
