"""
The two exact tests the experiment reports, for counts too small to approximate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# %% a count out of a total


@dataclass(frozen=True, kw_only=True)
class ObservedShare:
    """
    How many of a number of cases something happened in.
    """

    count: int
    """
    The cases it happened in.
    """

    total: int
    """
    All cases.
    """

    def interval(self, *, confidence: float = 0.95) -> tuple[float, float]:
        """
        :param confidence: How often such an interval holds the true share, at least.
        :return: The lowest and highest true share the count is compatible with, by the
            method of Clopper and Pearson.
        """
        tail = (1 - confidence) / 2
        low, high = 0.0, 1.0
        if self.count > 0:
            low = self.share_where(upper_tail=1 - tail, count=self.count - 1)
        if self.count < self.total:
            high = self.share_where(upper_tail=tail, count=self.count)
        return low, high

    def share_where(self, *, upper_tail: float, count: int) -> float:
        """
        :param upper_tail: A probability.
        :param count: A count.
        :return: The true share at which seeing at most *count* has that probability.
        """
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            if self.probability_at_most(count=count, share=middle) > upper_tail:
                low = middle
            else:
                high = middle
        return (low + high) / 2

    def probability_at_most(self, *, count: int, share: float) -> float:
        """
        :param count: A count.
        :param share: The true share.
        :return: The probability of seeing at most *count* in :attr:`total` cases.
        """
        return sum(
            math.comb(self.total, seen)
            * share**seen
            * (1 - share) ** (self.total - seen)
            for seen in range(count + 1)
        )

    def __str__(self) -> str:
        """
        :return: The count, the total and the interval in per cent.
        """
        low, high = self.interval()
        return f"{self.count}/{self.total} ({low:.0%} to {high:.0%})"


# %% two arms on the same cases


@dataclass(frozen=True, kw_only=True)
class PairedDifference:
    """
    The cases on which two arms differ.
    """

    first_only: int
    """
    The cases only the first arm got right.
    """

    second_only: int
    """
    The cases only the second arm got right.
    """

    @property
    def probability(self) -> float:
        """
        How likely a split at least this uneven is if the arms are equally good: the
        exact two-sided test of McNemar.
        """
        differing = self.first_only + self.second_only
        fewer = min(self.first_only, self.second_only)
        tail = sum(math.comb(differing, seen) for seen in range(fewer + 1))
        return min(1.0, 2 * tail / 2**differing)
