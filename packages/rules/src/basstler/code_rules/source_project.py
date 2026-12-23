"""
The project a source file belongs to, and whether that project depends on basstler.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from basstler.code_rules.package_boundaries import InstalledLibraries
from basstler.json_model import ValidatedJSONModel
from basstler.locations import WorkspaceLocation
from basstler.package_map import (
    Distribution,
    ProjectTable,
    RequirementSpecifier,
    Workspace,
)
from basstler.text_file import TextFile


class ProjectMetadata(ValidatedJSONModel):
    """
    What a project's ``pyproject.toml`` states about the distribution it builds.
    """

    project: ProjectTable | None = None
    """
    Its ``[project]`` table; none where it builds no distribution or states it elsewhere.
    """


@dataclass(frozen=True, kw_only=True)
class SourceProject:
    """
    A directory holding a ``pyproject.toml``, and the source files below it.
    """

    directory: Path
    """
    The directory.
    """

    @classmethod
    def from_source_file(cls, *, path: Path) -> SourceProject | None:
        """
        :param path: A source file.
        :return: The innermost project holding the file; none where there is none.
        """
        return next(
            (
                cls(directory=directory)
                for directory in path.resolve().parents
                if (directory / WorkspaceLocation.METADATA).is_file()
            ),
            None,
        )

    @property
    def depends_on_basstler(self) -> bool:
        """
        Whether basstler is installed wherever the project's code runs: the project
        requires one of its distributions, is one, or is the workspace of them all.

        A requirement only its development needs is none of its code's.
        """
        if any(
            directory.is_dir()
            for directory in Workspace(
                root=self.directory
            ).namespace_package.directories
        ):
            return True
        project = ProjectMetadata.from_json(
            data=tomllib.loads(
                TextFile(path=self.directory / WorkspaceLocation.METADATA).read()
            )
        ).project
        if project is None:
            return False
        distribution_names = {
            InstalledLibraries.canonical_distribution_name(name=name)
            for name in (
                project.name,
                *(
                    RequirementSpecifier(text=text).distribution_name
                    for text in project.dependencies
                ),
            )
        }
        return not distribution_names.isdisjoint(Distribution)
