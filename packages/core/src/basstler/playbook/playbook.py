"""
The components a project runs basstler with, and where a project declares its own.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from basstler.locations import ProjectLocation
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution, RegisteredHookSteps
from basstler.playbook.exceptions import ComponentNotInPlaybook, PlaybookNotDeclared
from basstler.playbook.hook_step import HookStep, HookStepGroup, HookStepSource
from basstler.python_source_file import PythonSourceFile

# %% playbooks


@dataclass(frozen=True, kw_only=True)
class Playbook(HookStepSource):
    """
    The components a project runs basstler with, in order.
    """

    components: tuple[PlaybookComponent, ...]
    """
    Each component in force, in the order its kind's consumer uses them.
    """

    def add_components(self, *components: PlaybookComponent) -> Playbook:
        """
        :param components: Components to add after those the playbook holds.
        :return: A playbook holding both.
        """
        return Playbook(components=(*self.components, *components))

    def without_components(self, *components: PlaybookComponent) -> Playbook:
        """
        :param components: Components the playbook holds, to leave out.
        :return: A playbook holding every other component.
        :raises ComponentNotInPlaybook: If one of *components* is not in the playbook.
        """
        for component in components:
            if component not in self.components:
                raise ComponentNotInPlaybook(component=component)
        return Playbook(
            components=tuple(
                component
                for component in self.components
                if component not in components
            )
        )

    def components_of[ComponentType: PlaybookComponent](
        self, *, kind: type[ComponentType]
    ) -> tuple[ComponentType, ...]:
        """
        :param kind: A component kind.
        :return: The playbook's components of that kind, in order.
        """
        return tuple(
            component for component in self.components if isinstance(component, kind)
        )

    def steps_in_group[StepType: HookStep](
        self, *, kind: type[StepType], group: HookStepGroup
    ) -> Iterator[StepType]:
        return (step for step in self.components_of(kind=kind) if step.group is group)


@dataclass(frozen=True, kw_only=True)
class DefaultPlaybook(Playbook):
    """
    The playbook of every installed distribution's contribution and hook steps.
    """

    components: tuple[PlaybookComponent, ...] = field(
        default_factory=PackageContribution.installed_playbook_components
    )
    """
    The components of
    :meth:`PackageContribution.installed_playbook_components`.
    """


# %% a project's own playbook


class PlaybookFileVariable(StrEnum):
    """
    The module-level names a project's playbook module is read through.
    """

    PLAYBOOK = "BASSTLER_PLAYBOOK"
    """
    The :class:`Playbook` the project runs basstler with.
    """


@dataclass(frozen=True, kw_only=True)
class PlaybookFile:
    """
    The module at a project's root that declares the project's own playbook.
    """

    project_root: Path
    """
    The root of the project.
    """

    @property
    def path(self) -> Path:
        """
        Where the module is, whether or not it exists.
        """
        return self.project_root / ProjectLocation.PLAYBOOK

    def hook_steps(self) -> HookStepSource:
        """
        :return: What the project's hooks read their steps from, holding the same steps
            as :meth:`read` in the same order; without a playbook module, a step's own
            module is imported only once it is its turn.
        """
        return self.read() if self.path.is_file() else RegisteredHookSteps()

    def read(self) -> Playbook:
        """
        :return: The playbook the module declares, or a :class:`DefaultPlaybook` when
            the project has no such module.
        :raises PlaybookNotDeclared: If the module declares no :class:`Playbook` under
            :attr:`PlaybookFileVariable.PLAYBOOK`.
        """
        if not self.path.is_file():
            return DefaultPlaybook()
        module = PythonSourceFile(path=self.path).load_module()
        playbook = vars(module).get(PlaybookFileVariable.PLAYBOOK)
        if not isinstance(playbook, Playbook):
            raise PlaybookNotDeclared(
                path=self.path, variable=PlaybookFileVariable.PLAYBOOK
            )
        return playbook
