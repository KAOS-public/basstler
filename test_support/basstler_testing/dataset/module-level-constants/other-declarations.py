"""
A module whose module-level declarations are no constants, and whose names in capitals
are declared elsewhere.
"""

from __future__ import annotations

import logging
import typing
from enum import Enum

from typing import NewType, ParamSpec, TypeVar, TypeVarTuple

T = TypeVar("T")

K = typing.TypeVar("K")

P = ParamSpec("P")

TS = TypeVarTuple("TS")

ID = NewType("ID", int)

Names = tuple[str, ...]

logger = logging.getLogger(__name__)

__all__ = ["Limit"]


class Limit(Enum):
    """
    An enum, whose members are named in capitals.
    """

    RETRIES = 3
    """
    How often a request is sent again.
    """
