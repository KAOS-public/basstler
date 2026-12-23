"""
The components a project runs basstler with, and where a project declares its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from basstler.locations import ProjectLocation, WorkspaceLocation
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.exceptions import ComponentNotInPlaybook, PlaybookNotDeclared
from basstler.python_source_file import PythonSourceFile

# %% playbooks


@dataclass(frozen=True, kw_only=True)
class Playbook:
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


@dataclass(frozen=True, kw_only=True)
class DefaultPlaybook(Playbook):
    """
    The playbook of every installed distribution's contribution.
    """

    components: tuple[PlaybookComponent, ...] = field(
        default_factory=PackageContribution.installed_playbook_components
    )
    """
    The components of every installed contribution, in the order of
    :meth:`PackageContribution.installed_package_contributions`.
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

    @classmethod
    def from_project_file(cls, *, path: Path) -> PlaybookFile:
        """
        :param path: A file of a project.
        :return: The innermost playbook module above the file in its repository; where
            there is none, the one the repository's root would hold. The current
            directory's for a file in no repository.
        """
        repository_root = cls.repository_root_above(directory=path.parent)
        if repository_root is None:
            return cls(project_root=Path.cwd())
        return next(
            (
                playbook_file
                for directory in path.resolve().parents
                if directory.is_relative_to(repository_root)
                and (playbook_file := cls(project_root=directory)).is_present
            ),
            cls(project_root=repository_root),
        )

    @staticmethod
    def repository_root_above(*, directory: Path) -> Path | None:
        """
        :param directory: A directory.
        :return: The root of the innermost repository holding it; none where none does.
        """
        resolved = directory.resolve()
        return next(
            (
                candidate
                for candidate in (resolved, *resolved.parents)
                if (candidate / WorkspaceLocation.GIT_DIRECTORY).exists()
            ),
            None,
        )

    @property
    def is_of_current_repository(self) -> bool:
        """
        Whether the project lies in the repository of the current directory, whose code
        the user chose to run; without any repository, whether neither lies in one.
        """
        return self.repository_root_above(
            directory=self.project_root
        ) == self.repository_root_above(directory=Path.cwd())

    @property
    def path(self) -> Path:
        """
        Where the module is, whether or not it exists.
        """
        return self.project_root / ProjectLocation.PLAYBOOK

    @property
    def is_present(self) -> bool:
        """
        Whether the project has the module.
        """
        return self.path.is_file()

    def read(self) -> Playbook:
        """
        :return: The playbook the module declares, or a :class:`DefaultPlaybook` when
            the project has no such module.
        :raises PlaybookNotDeclared: If the module declares no :class:`Playbook` under
            :attr:`PlaybookFileVariable.PLAYBOOK`.
        """
        if not self.is_present:
            return DefaultPlaybook()
        module = PythonSourceFile(path=self.path).load_module()
        playbook = vars(module).get(PlaybookFileVariable.PLAYBOOK)
        if not isinstance(playbook, Playbook):
            raise PlaybookNotDeclared(
                path=self.path, variable=PlaybookFileVariable.PLAYBOOK
            )
        return playbook
