"""
One command of a command-line tool, and how a tool finds every one of its commands: a
command is a subclass, which :meth:`Command.every_command` finds.
"""

from __future__ import annotations

import argparse
import functools
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypeVar

from cyclopts import Group, validators

from basstler.class_name import HyphenatedClassName
from basstler.class_property import classproperty

# %% parameter groups

plan_item_selection = Group(
    "Item selection", validator=validators.LimitedChoice(1), default_parameter=None
)
"""
The two ways a command names one plan item - by id or by branch - of which exactly one
is given.
"""

# %% a command


CommandType = TypeVar("CommandType", bound="Command")
"""
The concrete command type one tool's commands are found as.
"""


@dataclass(frozen=True, kw_only=True)
class Command(HyphenatedClassName, ABC):
    """
    One operation a command-line tool offers, whose name follows from its class name and
    whose description each subclass declares.
    """

    @classmethod
    @functools.cache
    def every_command(cls: type[CommandType]) -> tuple[CommandType, ...]:
        """
        Every command of the tool whose base this is asked of, in the order they are
        defined.

        Asked of a tool's own base, never of :class:`Command` itself: only direct
        subclasses are found.

        :return: One instance of every direct subclass of the class asked.
        """
        return tuple(subclass() for subclass in cls.__subclasses__())

    @classproperty
    def invoked_as(cls) -> str:
        """
        The name it is invoked by on the command line: its class name in lower case,
        words joined by hyphens, without a trailing ``Command``.
        """
        return cls.hyphenated_class_name(suffix=Command.__name__)

    @classproperty
    @abstractmethod
    def description(cls) -> str:
        """
        What it does, as ``--help`` puts it.
        """

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        Declare this command's own flags.

        Concrete rather than abstract: most commands take none, and requiring an empty
        override of every one of them would say nothing.

        :param parser: The subparser to declare them on.
        """
