"""
A property that answers on the class rather than on an instance.

Copied from krrood :cite:`krrood` (``krrood.patterns.classproperty``), whose release
26.11.0 lets a subclass that supplies no value for an abstract one be instantiated.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final, cast


@dataclass(kw_only=True, init=False, eq=False)
class classproperty[Value]:
    """
    Reads a value off the class itself, and stays abstract until one is supplied.

    An abstract accessor answers with the descriptor instead of calling it, so
    :class:`abc.ABCMeta` still counts it as abstract on a subclass that supplies
    nothing.
    """

    # Final keeps Value covariant, so a subclass may answer with a narrower type.
    accessor: Final[Callable[[Any], Value]]
    """
    The function answering the value, given the owning class.
    """

    def __init__(self, accessor: Callable[[Any], Value]) -> None:
        """:param accessor: The function answering the value, given the owning class."""
        self.accessor = accessor
        self.__isabstractmethod__ = getattr(accessor, "__isabstractmethod__", False)
        self.__doc__ = accessor.__doc__

    def __get__(self, instance: Any, owner: type | None = None) -> Value:
        """:param instance: The instance read through, absent on class access.
        :param owner: The class read from.
        :return: The value for the owning class, or this descriptor while it is
            abstract."""
        if self.__isabstractmethod__:
            return cast(Value, self)
        return self.accessor(owner if owner is not None else type(instance))
