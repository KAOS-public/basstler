"""
The pair of what stands at the base and at the head of one comparison.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from basstler.pair import Pair, Side

# %% the pair


@dataclass(kw_only=True, unsafe_hash=True)
class BaseAndHead(Pair[Side]):
    """
    One thing as it is at the base and at the head of a comparison, be they commits,
    branches or what was read from them.
    """

    base: Side
    """
    What the comparison starts from, or a merge goes into.
    """

    head: Side
    """
    What is compared with the base, or merged into it.
    """

    def apply_to_each[Result](
        self, *, function: Callable[[Side], Result]
    ) -> BaseAndHead[Result]:
        return BaseAndHead(base=function(self.base), head=function(self.head))
