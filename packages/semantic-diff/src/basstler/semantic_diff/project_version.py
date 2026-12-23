"""
One commit of a project: its files cut into units, and what each name in them refers to.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.commit_modules import CommitModuleReader
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.resolution import (
    BUILTIN_NAMES,
    ModuleResolver,
    NameTarget,
    Resolution,
)
from basstler.code_catalogue.scopes import (
    DefinitionBinding,
    ImportedBinding,
    ImportPath,
    NameBinding,
)
from basstler.code_catalogue.source_module import SourceModule
from basstler.semantic_diff.units import FileUnits

# %% what a name refers to


class ReferentKind(StrEnum):
    """
    What kind of thing a name refers to.
    """

    DEFINITION = "definition"
    """
    A function, class or value one file of the project defines once.
    """

    MODULE = "module"
    """
    A file of the project.
    """

    LIBRARY = "library"
    """
    Something outside the project, known by its dotted path.
    """

    BUILTIN = "builtin"
    """
    A name Python always has.
    """

    VARIABLE = "variable"
    """
    A name of one file whose value the source does not decide.
    """


@dataclass(frozen=True)
class Referent:
    """
    What a name refers to.
    """

    kind: ReferentKind
    """
    What kind of thing it is.
    """

    file: PurePosixPath | None
    """
    The project's file defining it, ``None`` for anything outside the project.
    """

    path: str
    """
    Its path within the file, or its dotted path outside the project.
    """

    rest: tuple[str, ...] = ()
    """
    The attributes read from it.
    """


@dataclass(frozen=True)
class FileVariable:
    """
    A name of a file's top level.
    """

    file: PurePosixPath
    """
    The file.
    """

    name: str
    """
    The name.
    """


# %% one commit


@dataclass(frozen=True, eq=False)
class ProjectVersion:
    """
    One commit of a project.
    """

    reader: CommitModuleReader
    """
    Reads the commit's modules.
    """

    units_by_file: dict[PurePosixPath, FileUnits] = field(default_factory=dict)
    """
    The units of each file asked for so far.
    """

    referents: dict[tuple[PurePosixPath, tuple[str, ...]], Referent] = field(
        default_factory=dict
    )
    """
    What each dotted name asked for so far refers to.
    """

    @property
    def modules(self) -> Mapping[PurePosixPath, SourceModule]:
        """
        Every Python file that parses, by path.
        """
        return self.reader.modules

    def units_of(self, file: PurePosixPath) -> FileUnits:
        """
        :param file: A Python file of the commit that parses.
        :return: Its units.
        """
        if file not in self.units_by_file:
            self.units_by_file[file] = FileUnits(self.modules[file])
        return self.units_by_file[file]

    def bindings(self, file: PurePosixPath, name: str) -> frozenset[NameBinding]:
        """
        :param file: A Python file of the commit.
        :param name: A name.
        :return: Everything the file's top level binds the name to.
        """
        return self.modules[file].scopes.top_level.bindings.get(name, frozenset())

    def only_binding(self, file: PurePosixPath, name: str) -> NameBinding | None:
        """
        :param file: A Python file of the commit.
        :param name: A name.
        :return: What the file binds the name to, ``None`` unless it binds it once and
            whatever happens.
        """
        scope = self.modules[file].scopes.top_level
        bindings = self.bindings(file, name)
        if len(bindings) != 1 or name in scope.conditional_names:
            return None
        return next(iter(bindings))

    def resolved(self, file: PurePosixPath, path: tuple[str, ...]) -> Resolution:
        """
        :param file: A Python file of the commit.
        :param path: A dotted name read at its top level.
        :return: What the source says it refers to.
        """
        return ModuleResolver(
            self.modules[file].scopes, self.reader.resolver
        ).referred_to(path)

    def module_target(self, target: NameTarget) -> bool:
        """
        :param target: What a name refers to.
        :return: Whether it is a file of the project itself.
        """
        return (
            target.file is not None
            and self.modules[target.file].path.name == target.qualified_name
            and target.stands_for is None
        )

    def referent(self, file: PurePosixPath, path: tuple[str, ...]) -> Referent:
        """
        :param file: A Python file of the commit.
        :param path: A dotted name in it whose first name is looked up in the module.
        :return: What it refers to, as far as attributes of modules lead.
        """
        key = (file, path)
        if key not in self.referents:
            self.referents[key] = self.decided_referent(file, path)
        return self.referents[key]

    def decided_referent(self, file: PurePosixPath, path: tuple[str, ...]) -> Referent:
        """
        :meth:`referent` of a name not asked for before.

        :param file: As :meth:`referent`.
        :param path: As :meth:`referent`.
        :return: What it refers to.
        """
        name, rest = path[0], path[1:]
        scope = self.modules[file].scopes.top_level
        variable = Referent(ReferentKind.VARIABLE, file, name, rest)
        if not self.bindings(file, name):
            if name in BUILTIN_NAMES and not scope.has_wildcard_import:
                if name.startswith("__") and name != "__import__":
                    return variable
                return Referent(ReferentKind.BUILTIN, None, name, rest)
            return variable
        binding = self.only_binding(file, name)
        if isinstance(binding, DefinitionBinding):
            return Referent(ReferentKind.DEFINITION, file, name, rest)
        if not isinstance(binding, ImportedBinding):
            return variable
        return self.imported_referent(file, binding.path, rest) or variable

    def imported_referent(
        self, file: PurePosixPath, path: ImportPath, rest: tuple[str, ...] = ()
    ) -> Referent | None:
        """
        :param file: A Python file of the commit.
        :param path: What an import in it names.
        :param rest: The attributes read from that.
        :return: What they lead to, ``None`` when the source does not decide it.
        """
        for length in range(len(rest) + 1):
            target = self.reader.resolver.imported(path.attribute(rest[:length]), file)
            if not isinstance(target, NameTarget):
                return None
            if target.file is None:
                dotted = ".".join((target.qualified_name, *rest[length:]))
                return Referent(ReferentKind.LIBRARY, None, dotted)
            if self.module_target(target):
                continue
            return self.defined_referent(target, rest[length:])
        return Referent(ReferentKind.MODULE, target.file, target.qualified_name)

    def defined_referent(
        self, target: NameTarget, rest: tuple[str, ...]
    ) -> Referent | None:
        """
        :param target: Something a file of the project defines.
        :param rest: The attributes read from it.
        :return: What they lead to, ``None`` when its file may bind it to something
            else.
        """
        module = self.modules[target.file].path.name
        path = target.qualified_name.removeprefix(f"{module}.")
        binding = self.only_binding(target.file, path.partition(".")[0])
        if binding is None:
            return None
        return Referent(ReferentKind.DEFINITION, target.file, path, rest)

    @cached_property
    def names_imported(self) -> frozenset[str]:
        """
        The dotted path of everything some file imports, as the import names it.
        """
        return frozenset(
            ".".join(imported.path.parts)
            for module in self.modules.values()
            for imported in module.scope_reader.imported_names
            if not imported.path.level
        )

    # what other files read from a file

    @cached_property
    def reads_from_other_files(self) -> frozenset[FileVariable]:
        """
        Every name one file of the project reads from another: by importing it, or as an
        attribute of the file it imported.
        """
        found: set[FileVariable] = set()
        for file, module in self.modules.items():
            for imported in module.scope_reader.imported_names:
                parts = imported.path.parts
                found |= self.names_read(file, imported.path, len(parts))
            for path in self.attribute_paths(file):
                for binding in self.bindings(file, path[0]):
                    if isinstance(binding, ImportedBinding):
                        whole = binding.path.attribute(path[1:])
                        found |= self.names_read(file, whole, len(whole.parts))
        return frozenset(found)

    def names_read(
        self, file: PurePosixPath, path: ImportPath, length: int
    ) -> set[FileVariable]:
        """
        :param file: A file.
        :param path: A dotted path it reads.
        :param length: How many parts of the path to follow.
        :return: Each name the path reads from a file of the project on its way.
        """
        found: set[FileVariable] = set()
        for end in range(1 if not path.level else 0, length):
            holder = self.reader.resolver.module_at(path, file, end)
            if holder is not None and isinstance(
                holder, type(self.modules[file].scopes)
            ):
                found.add(FileVariable(holder.file, path.parts[end]))
        return found

    def attribute_paths(self, file: PurePosixPath) -> frozenset[tuple[str, ...]]:
        """
        :param file: A Python file of the commit.
        :return: Every dotted name of two or more parts in it.
        """
        source = self.modules[file].source
        return frozenset(
            path
            for node in ast.walk(source.tree)
            if isinstance(node, ast.Attribute)
            and (path := ParsedSource.dotted_path(node)) is not None
        )

    @cached_property
    def files_read_whole(self) -> frozenset[PurePosixPath]:
        """
        The files another imports every name of with ``import *``.
        """
        found: set[PurePosixPath] = set()
        for file, module in self.modules.items():
            for imported in module.scope_reader.imported_names:
                if imported.bound_name != "*":
                    continue
                target = self.reader.resolver.imported(imported.path, file)
                if isinstance(target, NameTarget) and target.file is not None:
                    found.add(target.file)
        return frozenset(found)

    def module_name(self, file: PurePosixPath) -> str:
        """
        :param file: A Python file of the commit.
        :return: The dotted path it is imported by.
        """
        return self.modules[file].path.name
