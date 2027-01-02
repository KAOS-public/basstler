"""
The pair of what something was before a change and what it is after it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from basstler.pair import Pair, Side

# %% the pair


@dataclass(kw_only=True, unsafe_hash=True)
class OldAndNew(Pair[Side]):
    """
    One thing before and after a change, be it a version of it, its name or its place,
    or the thing put in its stead.
    """

    old: Side
    """
    What it was before the change.
    """

    new: Side
    """
    What it is after the change.
    """

    @classmethod
    def from_unchanged(cls, *, side: Side) -> OldAndNew[Side]:
        """
        :param side: What the change leaves as it was.
        :return: The pair with it on both sides.
        """
        return cls(old=side, new=side)

    def apply_to_each[Result](
        self, *, function: Callable[[Side], Result]
    ) -> OldAndNew[Result]:
        return OldAndNew(old=function(self.old), new=function(self.new))
