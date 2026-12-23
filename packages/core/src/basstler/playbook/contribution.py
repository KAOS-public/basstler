"""
What one distribution adds to the default playbook, and how the installed contributions
and hook steps are found.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import entry_points

from basstler.class_property import classproperty
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.exceptions import MisregisteredHookStep
from basstler.playbook.hook_step import HookStep, HookStepGroup

# %% registration


class ContributionEntryPointGroup(StrEnum):
    """
    The entry point group an installed distribution registers its contribution under.
    """

    CONTRIBUTIONS = "basstler.contributions"
    """
    Each entry names a :class:`PackageContribution` subclass.
    """


# %% contributions


class PackageContribution(ABC):
    """
    The components one distribution adds to the default playbook.
    """

    @classproperty
    @abstractmethod
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        """
        The distribution's components, in the order a playbook lists them.
        """

    @classmethod
    def installed_package_contributions(cls) -> tuple[type[PackageContribution], ...]:
        """
        :return: Every contribution an installed distribution registers under
            :attr:`ContributionEntryPointGroup.CONTRIBUTIONS`, in the order of their
            entry point names.
        """
        registered = entry_points(group=ContributionEntryPointGroup.CONTRIBUTIONS)
        return tuple(
            entry.load() for entry in sorted(registered, key=lambda entry: entry.name)
        )

    @classmethod
    def installed_playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        """
        :return: The components of every contribution in
            :meth:`installed_package_contributions`, in that order, then every step in
            :class:`RegisteredHookSteps`.
        :raises MisregisteredHookStep: If a contribution holds a hook step, which no hook
            would find there.
        """
        steps = RegisteredHookSteps()
        contributed = []
        for contribution in cls.installed_package_contributions():
            for component in contribution.playbook_components:
                if isinstance(component, HookStep):
                    step_class = type(component)
                    raise MisregisteredHookStep(
                        step_path=f"{step_class.__module__}:{step_class.__name__}",
                        registration=contribution.__name__,
                    )
                contributed.append(component)
        return (
            *contributed,
            *(
                step
                for group in HookStepGroup
                for step in steps.steps_in_group(kind=HookStep, group=group)
            ),
        )


# %% hook steps


@dataclass(frozen=True, kw_only=True)
class RegisteredHookSteps:
    """
    The hook steps the installed distributions register, each imported only once it is
    its turn.
    """

    def steps_in_group[StepType: HookStep](
        self, *, kind: type[StepType], group: HookStepGroup
    ) -> Iterator[StepType]:
        """
        :param kind: The kind of step the hook runs.
        :param group: The moment to list the steps of.
        :return: The steps of that moment, in the order of their entry point names.
        :raises MisregisteredHookStep: If an entry's step is of another kind or group.
        """
        for entry in sorted(entry_points(group=group), key=lambda entry: entry.name):
            step = entry.load()()
            if not isinstance(step, kind) or step.group is not group:
                raise MisregisteredHookStep(step_path=entry.value, registration=group)
            yield step
