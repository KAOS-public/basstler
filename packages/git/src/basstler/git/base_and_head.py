"""
The pair of what stands at the base and at the head of one comparison.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Generic, TypeVar

from krrood.patterns.subclass_safe_generic import SubClassSafeGeneric

# %% the pair

Side = TypeVar("Side")
"""
The type of what stands on each side of a pair.
"""


@dataclass(kw_only=True)
# krrood narrows no field whose type is a parameter in the `class Name[Side]` syntax.
class BaseAndHead(Generic[Side], SubClassSafeGeneric):  # noqa: UP046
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

    def __iter__(self) -> Iterator[Side]:
        """
        :return: The base's side, then the head's.
        """
        return iter((self.base, self.head))

    def apply_to_each[Result](
        self, *, function: Callable[[Side], Result]
    ) -> BaseAndHead[Result]:
        """
        :param function: What to derive from one side.
        :return: What it gives for each side.
        """
        return BaseAndHead(base=function(self.base), head=function(self.head))
