"""
How some numbers are spread, told by numbers that occurred.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True, kw_only=True)
class Spread:
    """
    Some numbers, at least one, in any order.
    """

    values: tuple[float, ...]
    """
    The numbers.
    """

    @cached_property
    def _rising_values(self) -> tuple[float, ...]:
        """
        The numbers, the smallest first.
        """
        return tuple(sorted(self.values))

    def value_at(self, *, share: float) -> float:
        """
        :param share: A part of the numbers, from 0 to 1.
        :return: The smallest number that at least that part of them does not exceed.
        """
        position = math.ceil(share * len(self.values)) - 1
        return self._rising_values[max(0, position)]

    @property
    def middle(self) -> float:
        """
        The number half of them do not exceed.
        """
        return self.value_at(share=0.5)

    @property
    def mean(self) -> float:
        """
        Their average.
        """
        return sum(self.values) / len(self.values)
