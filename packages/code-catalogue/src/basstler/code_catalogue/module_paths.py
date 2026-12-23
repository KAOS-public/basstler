"""
The dotted path each Python file of a commit is imported by.
"""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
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

    package_prefix: tuple[str, ...] = ()
    """
    The names a project puts before the dotted path of what the directory holds, as one
    shipping it under another package's name does.
    """

    def holds(self, path: PurePosixPath) -> bool:
        """
        :param path: A file, relative to where :attr:`directory` is.
        :return: Whether it lies in a package shipped from the directory.
        """
        directory, parts = self.directory.parts, path.parts[:-1]
        if parts[: len(directory)] != directory:
            return False
        package = ".".join((*self.package_prefix, *parts[len(directory) :]))
        if not package:
            return self.holds_top_level_modules
        return any(fnmatchcase(package, name) for name in self.included) and not any(
            fnmatchcase(package, name) for name in self.excluded
        )

    def dotted_path(self, path: PurePosixPath) -> str:
        """
        :param path: A Python file the root holds.
        :return: The path it is imported by from the root.
        """
        return ".".join(
            (
                *self.package_prefix,
                *ImportRoots.module_names(path.relative_to(self.directory)),
            )
        )


# %% the project files that declare them


class PathList(RawValueReader):
    """
    Paths a project file gives as a list or as one text separated by spaces.
    """

    def read(self, value: Any) -> Any:
        return value.split() if isinstance(value, str) else value


class HatchBuildOptions(ValidatedJSONModel):
    """
    What hatch reads of the files it builds from.
    """

    packages: tuple[PurePosixPath, ...] | None = None
    """
    The packages shipped, each imported from the directory holding it.
    """

    sources: tuple[PurePosixPath, ...] | dict[PurePosixPath, PurePosixPath] | None = (
        None
    )
    """
    The directories whose content is shipped without their own path, or the path each
    is shipped at instead.
    """


class HatchTargets(ValidatedJSONModel):
    """
    What hatch builds, each with options in place of the general ones.
    """

    wheel: HatchBuildOptions = HatchBuildOptions()
    """
    The wheel's options.
    """


class HatchBuild(HatchBuildOptions):
    """
    Hatch's options for every target.
    """

    targets: HatchTargets = HatchTargets()
    """
    The options of single targets.
    """


class HatchTable(ValidatedJSONModel):
    """
    The build backend's table of a ``pyproject.toml``.
    """

    build: HatchBuild = HatchBuild()
    """
    What is built.
    """

    @property
    def import_roots(self) -> tuple[ImportRoot, ...]:
        """
        The import roots it declares for the wheel.
        """
        wheel = self.build.targets.wheel
        packages = wheel.packages if wheel.packages is not None else self.build.packages
        sources = wheel.sources if wheel.sources is not None else self.build.sources
        shipped_at = (
            sources
            if isinstance(sources, dict)
            else dict.fromkeys(sources or (), PurePosixPath())
        )
        return (
            *(
                ImportRoot(package.parent, (package.name, f"{package.name}.*"))
                for package in packages or ()
                if package not in shipped_at
            ),
            *(
                ImportRoot(
                    directory,
                    holds_top_level_modules=True,
                    package_prefix=destination.parts,
                )
                for directory, destination in shipped_at.items()
            ),
        )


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
        The import roots it declares: those of its packages, and one for each package
        mapped to a directory of its own.
        """
        listed = self.packages if isinstance(self.packages, tuple) else ("*",)
        return (
            *self.shared_roots,
            *(
                ImportRoot(directory, listed, package_prefix=tuple(package.split(".")))
                for package, directory in self.package_directories.items()
                if package
            ),
        )

    @property
    def shared_roots(self) -> tuple[ImportRoot, ...]:
        """
        The import roots of the packages without a directory of their own; without
        packages, that of the directory the empty name is mapped to.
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


class FlitModule(ValidatedJSONModel):
    """
    What flit reads of the module it ships.
    """

    name: str | None = None
    """
    Its dotted path, ``None`` when it is named as the project is.
    """


class FlitTable(ValidatedJSONModel):
    """
    Flit's table of a ``pyproject.toml``.
    """

    module: FlitModule = FlitModule()
    """
    The module shipped.
    """

    @staticmethod
    def import_roots(module: str) -> tuple[ImportRoot, ...]:
        """
        :param module: The dotted path of the module shipped.
        :return: The directories flit looks for it in.
        """
        return tuple(
            ImportRoot(PurePosixPath(directory), (module, f"{module}.*"))
            for directory in ("", "src")
        )


class ToolTables(ValidatedJSONModel):
    """
    The tables of a ``pyproject.toml`` that declare import roots.
    """

    flit: FlitTable = FlitTable()
    """
    Flit's.
    """

    hatch: HatchTable = HatchTable()
    """
    Hatch's.
    """

    pytest: PytestTable = PytestTable()
    """
    Pytest's.
    """

    setuptools: SetuptoolsTable = SetuptoolsTable()
    """
    Setuptools'.
    """


class BuildSystemTable(ValidatedJSONModel):
    """
    What builds a project.
    """

    build_backend: Annotated[str, Field(alias="build-backend")] = ""
    """
    The module building it.
    """


class ProjectTable(ValidatedJSONModel):
    """
    What a project says of itself.
    """

    name: str | None = None
    """
    The name it is published by.
    """


class ProjectImportRoots(ValidatedJSONModel):
    """
    What a ``pyproject.toml`` says of the directories its modules are imported from.
    """

    build_system: Annotated[BuildSystemTable, Field(alias="build-system")] = (
        BuildSystemTable()
    )
    """
    What builds the project.
    """

    project: ProjectTable = ProjectTable()
    """
    The project itself.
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
            *self.flit_roots,
            *self.tool.hatch.import_roots,
            *self.tool.setuptools.import_roots,
            *(
                ImportRoot(directory, holds_top_level_modules=True)
                for directory in self.tool.pytest.import_paths
            ),
        )

    @property
    def flit_roots(self) -> tuple[ImportRoot, ...]:
        """
        The import roots of a project flit builds.
        """
        if not self.build_system.build_backend.startswith("flit"):
            return ()
        module = self.tool.flit.module.name or self.project.name
        return (
            () if module is None else FlitTable.import_roots(module.replace("-", "_"))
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

    known_declared_paths: dict[PurePosixPath, tuple[ModulePath, ...]] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    :meth:`declared_paths` of each file asked for so far.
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

    @cached_property
    def roots_by_directory(self) -> Mapping[PurePosixPath, tuple[ImportRoot, ...]]:
        """
        The import roots, by directory.
        """
        found: dict[PurePosixPath, tuple[ImportRoot, ...]] = {}
        for root in self.roots:
            found[root.directory] = (*found.get(root.directory, ()), root)
        return found

    def roots_holding(self, path: PurePosixPath) -> tuple[ImportRoot, ...]:
        """
        :param path: A Python file.
        :return: The import roots holding it, the deepest first.
        """
        return tuple(
            root
            for directory in path.parents
            for root in self.roots_by_directory.get(directory, ())
            if root.holds(path)
        )

    @staticmethod
    def module_names(path: PurePosixPath) -> tuple[str, ...]:
        """
        :param path: A Python file, from some directory.
        :return: The names an import from that directory reaches it by.
        """
        names = path.with_suffix("").parts
        if path.name == PythonFileName.PACKAGE_INITIALIZER and names[:-1]:
            return names[:-1]
        return names

    def declared_paths(self, path: PurePosixPath) -> tuple[ModulePath, ...]:
        """
        :param path: A Python file.
        :return: The dotted path it is imported by from each import root holding it, the
            deepest root's first.
        """
        if path in self.known_declared_paths:
            return self.known_declared_paths[path]
        found = {
            root.dotted_path(path): root.directory
            for root in reversed(self.roots_holding(path))
        }
        declared = tuple(
            ModulePath(name, directory) for name, directory in reversed(found.items())
        )
        self.known_declared_paths[path] = declared
        return declared

    def possible_paths(self, path: PurePosixPath) -> frozenset[str]:
        """
        :param path: A Python file, or a link to a directory of them.
        :return: The dotted paths no project file declares that still reach it from a
            directory above its import root, or, without one, from the first directory
            that is no package.
        """
        names = self.module_names(path)
        own_lengths = [
            len(path.parent.relative_to(root.directory).parts) + 1
            for root in self.roots_holding(path)
        ]
        shortest = (
            max(own_lengths) + 1
            if own_lengths
            else self.module_path(path).name.count(".") + 1
        )
        return frozenset(
            ".".join(names[-length:]) for length in range(shortest, len(names) + 1)
        )

    def module_path(self, path: PurePosixPath) -> ModulePath:
        """
        :param path: A Python file.
        :return: The dotted path it is known by: the one it is imported by from the
            deepest import root holding it; without one, the path through every
            enclosing directory that is a package.
        """
        declared = self.declared_paths(path)
        if declared:
            return declared[0]
        start = path.parent
        while start in self.package_directories and start.parts:
            start = start.parent
        return ModulePath(".".join(self.module_names(path.relative_to(start))), None)
