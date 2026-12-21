"""
The dotted path each Python file of a commit is imported by.
"""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath
from typing import Annotated, Any

from pydantic import AliasPath, Field

from basstler.json_model import RawValueReader, ValidatedJSONModel
from basstler.locations import FileSuffix

# %% file names


class PythonFileName(StrEnum):
    """
    The names Python gives files of a special role.
    """

    PACKAGE_INITIALIZER = f"__init__{FileSuffix.PYTHON}"
    """
    The file that makes a directory a package, its own module the package's.
    """


# %% the project files that declare import roots


class PathList(RawValueReader):
    """
    Paths a project file gives as a list or as one text separated by spaces.
    """

    def read(self, value: Any) -> Any:
        return value.split() if isinstance(value, str) else value


class HatchTable(ValidatedJSONModel):
    """
    The build backend's table of a ``pyproject.toml``.
    """

    wheel_packages: Annotated[
        tuple[PurePosixPath, ...],
        Field(validation_alias=AliasPath("build", "targets", "wheel", "packages")),
    ] = ()
    """
    The packages hatch puts in the wheel, each imported from the directory holding it.
    """


class PytestTable(ValidatedJSONModel):
    """
    Pytest's table of a ``pyproject.toml``.
    """

    import_paths: Annotated[
        tuple[PurePosixPath, ...],
        Field(validation_alias=AliasPath("ini_options", "pythonpath")),
        PathList(),
    ] = ()
    """
    The directories pytest puts on the import path.
    """


class ToolTables(ValidatedJSONModel):
    """
    The tables of a ``pyproject.toml`` that declare import roots.
    """

    hatch: HatchTable = HatchTable()
    """
    The build backend's.
    """

    pytest: PytestTable = PytestTable()
    """
    Pytest's.
    """


class ProjectImportRoots(ValidatedJSONModel):
    """
    What a ``pyproject.toml`` says of the directories its modules are imported from.
    """

    tool: ToolTables = ToolTables()
    """
    The tables of the project's tools.
    """

    @property
    def directories(self) -> tuple[PurePosixPath, ...]:
        """
        Every directory it declares modules are imported from, relative to its own.
        """
        return (
            *(package.parent for package in self.tool.hatch.wheel_packages),
            *self.tool.pytest.import_paths,
        )


# %% dotted paths


@dataclass(frozen=True)
class ModulePath:
    """
    The dotted path a file is known by.
    """

    name: str
    """
    The dotted path.
    """

    import_root: PurePosixPath | None
    """
    The declared import root it starts from, ``None`` for a file under none.
    """


@dataclass(frozen=True)
class ImportRoots:
    """
    The directories of a commit modules are imported from.
    """

    paths: Collection[PurePosixPath]
    """
    Every file of the commit.
    """

    directories: tuple[PurePosixPath, ...] = ()
    """
    The import roots the commit's project files declare, the longest path first.
    """

    @classmethod
    def from_project_files(
        cls,
        paths: Collection[PurePosixPath],
        project_files: Mapping[PurePosixPath, str],
    ) -> ImportRoots:
        """
        :param paths: Every file of the commit.
        :param project_files: The text of each ``pyproject.toml`` among them.
        :return: The import roots they declare; a project file under an import root
            another declares is data of that root's modules and declares none.
        """
        roots: list[PurePosixPath] = []
        for path in sorted(project_files, key=lambda path: len(path.parts)):
            if any(path.is_relative_to(root) for root in roots):
                continue
            declared = ProjectImportRoots.from_json(tomllib.loads(project_files[path]))
            roots.extend(path.parent / directory for directory in declared.directories)
        return cls(
            paths,
            tuple(sorted(set(roots), key=lambda root: len(root.parts), reverse=True)),
        )

    @cached_property
    def package_directories(self) -> frozenset[PurePosixPath]:
        """
        The directories holding a package initializer.
        """
        return frozenset(
            path.parent
            for path in self.paths
            if path.name == PythonFileName.PACKAGE_INITIALIZER
        )

    def module_path(self, path: PurePosixPath) -> ModulePath:
        """
        :param path: A Python file.
        :return: The dotted path it is imported by from the import root holding it;
            without one, the path through every enclosing directory that is a package.
        """
        root = next(
            (root for root in self.directories if path.is_relative_to(root)), None
        )
        start = root
        if start is None:
            start = path.parent
            while start in self.package_directories:
                start = start.parent
        module = path.relative_to(start).with_suffix("")
        parts = (
            module.parts[:-1]
            if path.name == PythonFileName.PACKAGE_INITIALIZER and module.parts[:-1]
            else module.parts
        )
        return ModulePath(".".join(parts), root)
