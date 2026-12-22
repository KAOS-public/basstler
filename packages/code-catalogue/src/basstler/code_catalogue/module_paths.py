"""
The dotted path each Python file of a commit is imported by.
"""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from fnmatch import fnmatchcase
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


# %% import roots


@dataclass(frozen=True)
class ImportRoot:
    """
    A directory modules are imported from, with the packages a project ships from it.
    """

    directory: PurePosixPath
    """
    The directory, relative to the project file declaring it or to the commit's root.
    """

    included: tuple[str, ...] = ("*",)
    """
    The shell-style patterns of the dotted paths of the packages shipped.
    """

    excluded: tuple[str, ...] = ()
    """
    The patterns of those left out though :attr:`included` matches them.
    """

    holds_top_level_modules: bool = False
    """
    Whether a file right in the directory is imported from it too, as from one on the
    import path.
    """

    def holds(self, path: PurePosixPath) -> bool:
        """
        :param path: A file, relative to where :attr:`directory` is.
        :return: Whether it lies in a package shipped from the directory.
        """
        directory, parts = self.directory.parts, path.parts[:-1]
        if parts[: len(directory)] != directory:
            return False
        package = ".".join(parts[len(directory) :])
        if not package:
            return self.holds_top_level_modules
        return any(fnmatchcase(package, name) for name in self.included) and not any(
            fnmatchcase(package, name) for name in self.excluded
        )


# %% the project files that declare them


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


class PackageSearch(ValidatedJSONModel):
    """
    Setuptools' table saying where to look for the packages to ship.
    """

    where: Annotated[tuple[PurePosixPath, ...], PathList()] = (PurePosixPath(),)
    """
    The directories looked in, the project's own without any.
    """

    include: tuple[str, ...] = ("*",)
    """
    The patterns of the packages shipped.
    """

    exclude: tuple[str, ...] = ()
    """
    The patterns of those left out.
    """


class PackageDiscovery(ValidatedJSONModel):
    """
    What setuptools reads in place of a list of packages.
    """

    find: PackageSearch = PackageSearch()
    """
    Where the packages are looked for.
    """


class SetuptoolsTable(ValidatedJSONModel):
    """
    Setuptools' table of a ``pyproject.toml``.
    """

    packages: tuple[str, ...] | PackageDiscovery | None = None
    """
    The packages shipped, each by its own dotted path, or how they are found.
    """

    package_directories: Annotated[
        dict[str, PurePosixPath], Field(alias="package-dir")
    ] = Field(default_factory=dict)
    """
    The directory of each package, the empty name's holding every other.
    """

    @property
    def import_roots(self) -> tuple[ImportRoot, ...]:
        """
        The import roots it declares; without packages, those of the directory the empty
        name is mapped to.
        """
        if isinstance(self.packages, PackageDiscovery):
            search = self.packages.find
            return tuple(
                ImportRoot(directory, search.include, search.exclude)
                for directory in search.where
            )
        directory = self.package_directories.get("")
        if self.packages:
            return (ImportRoot(directory or PurePosixPath(), self.packages),)
        if self.packages is None and directory is not None:
            return (ImportRoot(directory),)
        return ()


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

    setuptools: SetuptoolsTable = SetuptoolsTable()
    """
    Setuptools'.
    """


class ProjectImportRoots(ValidatedJSONModel):
    """
    What a ``pyproject.toml`` says of the directories its modules are imported from.
    """

    tool: ToolTables = ToolTables()
    """
    The tables of the project's tools.
    """

    @classmethod
    def from_text(cls, text: str) -> ProjectImportRoots | None:
        """
        :param text: The text of a ``pyproject.toml``.
        :return: What it says, ``None`` when it is not TOML or gives one of the tables
            read another shape.
        """
        try:
            return cls.from_json(tomllib.loads(text))
        except ValueError:
            return None

    @property
    def import_roots(self) -> tuple[ImportRoot, ...]:
        """
        Every import root it declares, relative to its own directory.
        """
        return (
            *(
                ImportRoot(package.parent, (package.name, f"{package.name}.*"))
                for package in self.tool.hatch.wheel_packages
            ),
            *self.tool.setuptools.import_roots,
            *(
                ImportRoot(directory, holds_top_level_modules=True)
                for directory in self.tool.pytest.import_paths
            ),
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

    roots: tuple[ImportRoot, ...] = ()
    """
    The import roots the commit's project files declare, the longest path first.
    """

    unreadable_project_files: tuple[PurePosixPath, ...] = ()
    """
    The project files that cannot be read, ordered by path.
    """

    @classmethod
    def from_project_files(
        cls,
        paths: Collection[PurePosixPath],
        project_files: Mapping[PurePosixPath, str | None],
    ) -> ImportRoots:
        """
        :param paths: Every file of the commit.
        :param project_files: The text of each ``pyproject.toml`` among them, ``None``
            for one that is not UTF-8.
        :return: The import roots they declare; a project file under an import root
            another declares is data of that root's modules and declares none.
        """
        roots: list[ImportRoot] = []
        unreadable: list[PurePosixPath] = []
        for path in sorted(project_files, key=lambda path: (len(path.parts), path)):
            if any(root.holds(path) for root in roots):
                continue
            text = project_files[path]
            declared = None if text is None else ProjectImportRoots.from_text(text)
            if declared is None:
                unreadable.append(path)
                continue
            roots.extend(
                replace(root, directory=path.parent / root.directory)
                for root in declared.import_roots
            )
        return cls(
            paths,
            tuple(
                sorted(
                    dict.fromkeys(roots),
                    key=lambda root: len(root.directory.parts),
                    reverse=True,
                )
            ),
            tuple(sorted(unreadable)),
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
        root = next((root.directory for root in self.roots if root.holds(path)), None)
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
