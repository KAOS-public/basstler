"""
How many points the last weeks finished.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.recommender.wording import CountedNoun

# %% the pace


@dataclass(frozen=True, kw_only=True)
class WeeklyPace:
    """
    The points finished a week over the last weeks.
    """

    middle: float
    """
    The points of the middle week.
    """

    lowest: float
    """
    Those of the slowest week.
    """

    highest: float
    """
    Those of the fastest week.
    """

    unsized_count: int
    """
    How many of the finished pieces count as the middle size because nothing sizes them.
    """

    @property
    def text(self) -> str:
        """
        The pace in plain words, without its first capital and stop.
        """
        guessed = (
            f", the size of {CountedNoun(count=self.unsized_count, singular='finished piece').text}"
            " guessed"
            if self.unsized_count > 0
            else ""
        )
        return (
            f"{self.middle:g} points a week, between {self.lowest:g} and "
            f"{self.highest:g}{guessed}"
        )
