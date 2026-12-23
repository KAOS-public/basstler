"""
What the parts of an orchestrator's standing have in common.
"""

from __future__ import annotations

from collections.abc import Iterator
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from basstler.orchestration.standing.outside_text import UnreadablePart
from basstler.render_common import TemplatePage


@dataclass(frozen=True, kw_only=True)
class StandingPart(TemplatePage, ABC):
    """
    One part of an orchestrator's standing, printed on its own.
    """

    now: datetime
    """
    When it was made.
    """

    current_within: timedelta = timedelta(minutes=15)
    """
    How long after it was read a result still says how things are.
    """

    @property
    @abstractmethod
    def unreadable_parts(self) -> Iterator[UnreadablePart]:
        """
        Everything passed over because it could not be read, one entry each.
        """

    def is_current(self, *, read_at: datetime) -> bool:
        """
        :param read_at: When a result was read.
        :return: Whether it still says how things are.
        """
        return self.now - read_at <= self.current_within

    @staticmethod
    def printed_time(*, moment: datetime) -> str:
        """
        :param moment: A time.
        :return: It to the minute, in the time zone the whole report uses.
        """
        return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M}"

    @property
    def text(self) -> str:
        """
        The part as printed.
        """
        return self.render_template(part=self).strip()
