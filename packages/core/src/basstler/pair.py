"""
Two things of one kind, each standing on a side of its own.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass, fields
from typing import Generic, TypeVar

from krrood.patterns.subclass_safe_generic import SubClassSafeGeneric

# %% the pair

Side = TypeVar("Side")
"""
The type of what stands on each side of a pair.
"""


@dataclass(kw_only=True, unsafe_hash=True)
# krrood narrows no field whose type is a parameter in the `class Name[Side]` syntax.
class Pair(Generic[Side], SubClassSafeGeneric, ABC):  # noqa: UP046
    """
    Two things of one type, whose subclass names the two sides by its two fields.

    .. warning::
        A pair is hashed by its sides: never assign to one that is in use as a key.
    """

    def __iter__(self) -> Iterator[Side]:
        """
        :return: Both sides, in the order the subclass declares them.
        """
        return (vars(self)[side.name] for side in fields(self))

    @abstractmethod
    def apply_to_each[Result](
        self, *, function: Callable[[Side], Result]
    ) -> Pair[Result]:
        """
        :param function: What to derive from one side.
        :return: What it gives for each side.
        """
