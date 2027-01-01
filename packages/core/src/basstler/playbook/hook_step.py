"""
The steps a hook runs, and where a hook reads them from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.playbook.component import PlaybookComponent

# %% registration


class HookStepGroup(StrEnum):
    """
    The entry point groups an installed distribution registers its hook steps under, one
    for each moment steps run at.

    Each entry names a :class:`HookStep` subclass constructed with no arguments.
    """

    TURN_END_CHANGE_THE_WORK = "basstler.turn_end.change_the_work"
    """
    The end of a turn, while the work may still change.
    """

    TURN_END_ACT_ON_PUSHED_WORK = "basstler.turn_end.act_on_pushed_work"
    """
    The end of a turn, once no step changes the work any more.
    """


# %% the steps


@dataclass(frozen=True, kw_only=True)
class HookStep(PlaybookComponent, ABC):
    """
    One thing a playbook does when a hook runs; each kind of hook is a subclass.
    """

    @classproperty
    @abstractmethod
    def group(cls) -> HookStepGroup:
        """
        The moment the step runs at.
        """


class HookStepSource(Interface):
    """
    What a hook reads its steps from.
    """

    @abstractmethod
    def steps_in_group[StepType: HookStep](
        self, *, kind: type[StepType], group: HookStepGroup
    ) -> Iterator[StepType]:
        """
        :param kind: The kind of step the hook runs.
        :param group: The moment to list the steps of.
        :return: The steps of that moment, in the order they run.
        """
