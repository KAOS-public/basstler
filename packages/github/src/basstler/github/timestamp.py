"""
How GitHub writes a moment in time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, kw_only=True)
class GitHubTimestamp:
    """
    A moment as GitHub's payloads and searches write it, in UTC.
    """

    moment: datetime
    """
    The moment, held in any time zone.
    """

    def __str__(self) -> str:
        """:return: The moment in UTC, to the second."""
        return self.moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
