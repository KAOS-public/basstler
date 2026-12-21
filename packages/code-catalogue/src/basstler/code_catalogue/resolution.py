"""
What a name in a Python file refers to, decided from the source of its commit alone.
"""

from __future__ import annotations

import builtins
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.code_catalogue.references import UnknownReason
from basstler.code_catalogue.scopes import (
    DefinitionBinding,
    ImportedBinding,
    ImportPath,
    LocalPath,
    NameBinding,
    QualifiedNamePart,
    Scope,
    ScopeKind,
)
from basstler.locations import FileSuffix

BUILTINS = "builtins"
"""
The module defining the names every file may use without importing them.
"""

# %% what a name refers to


@dataclass(frozen=True)
class NameTarget:
    """
    A definition a name refers to.
    """

    qualified_name: str
    """
    Its qualified name, or the path it is imported by when no file read defines it.
    """

    file: PurePosixPath | None = None
    """
    The file defining it, ``None`` when no file read does.
    """


Resolution = NameTarget | UnknownReason
"""
The definition a name refers to, or why the source does not decide it.
"""


# %% one module


@dataclass(frozen=True)
class ModuleScopes:
    """
    The names one file binds at its top level and in each of its classes.
    """

    name: str
    """
    The dotted path the file is known by.
    """

    file: PurePosixPath
    """
    The file.
    """

    top_level: Scope
    """
    The names its top level binds.
    """

    classes: Mapping[LocalPath, Scope] = field(default_factory=dict)
    """
    The names the body of each of its classes binds, by where the class is.
    """


# %% following imports


@dataclass(frozen=True)
class FollowedImport:
    """
    An import of one file.
    """

    importer: PurePosixPath
    """
    The file importing it.
    """

    path: ImportPath
    """
    What it names.
    """


class ImportResolver(ABC):
    """
    Follows what an import names to the definition behind it.
    """

    @abstractmethod
    def imported(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        """
        :param path: What an import names.
        :param importer: The file importing it.
        :param followed: The imports already followed to reach it, so a cycle ends.
        :return: What it refers to.
        """


class ImportPathOnly(ImportResolver):
    """
    Takes every import at its word, for a file read without the rest of its commit.
    """

    def imported(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        return NameTarget(str(path))


@dataclass(frozen=True)
class RecordingImportResolver(ImportResolver):
    """
    Keeps what another resolver answered, so a file read once can be told to need no
    second reading where every answer is still the same.
    """

    resolver: ImportResolver
    """
    What answers.
    """

    answers: dict[ImportPath, Resolution] = field(default_factory=dict)
    """
    What each path asked for refers to, for the one file asking.
    """

    def imported(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        if path not in self.answers:
            self.answers[path] = self.resolver.imported(path, importer, followed)
        return self.answers[path]


# %% names within a module


@dataclass(frozen=True)
class ModuleResolver:
    """
    Decides what the names in one module refer to.
    """

    module: ModuleScopes
    """
    The module.
    """

    imports: ImportResolver = field(default_factory=ImportPathOnly)
    """
    What follows the names it imports.
    """

    def referred_to(
        self, path: tuple[str, ...], scopes: tuple[Scope, ...] = ()
    ) -> Resolution:
        """
        :param path: A dotted name in the module, split at its dots.
        :param scopes: The scopes seen from where it is, innermost first, without the
            module's top level.
        :return: What it refers to.
        """
        visible = (*scopes, self.module.top_level)
        name = path[0]
        for position, scope in enumerate(visible):
            bindings = scope.bindings.get(name)
            if bindings is None:
                continue
            if len(bindings) > 1:
                return UnknownReason.SEVERAL_BINDINGS
            if scope.kind is ScopeKind.CLASS and self.is_bound_outside(
                name, visible[position + 1 :]
            ):
                return UnknownReason.SEVERAL_BINDINGS
            return self.bound_to(next(iter(bindings)), path[1:])
        if self.module.top_level.has_wildcard_import:
            return UnknownReason.WILDCARD_IMPORT
        if name in dir(builtins):
            return NameTarget(QualifiedNamePart.SEPARATOR.join((BUILTINS, *path)))
        return UnknownReason.NAME_NOT_BOUND

    @staticmethod
    def is_bound_outside(name: str, scopes: tuple[Scope, ...]) -> bool:
        """
        :param name: A name a class body binds.
        :param scopes: The scopes around the class body.
        :return: Whether the name means something else before the class body binds it.
        """
        return name in dir(builtins) or any(name in scope.bindings for scope in scopes)

    def member(
        self,
        path: tuple[str, ...],
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        """
        :param path: A dotted name read from the module by an import.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What it refers to.
        """
        bindings = self.module.top_level.bindings.get(path[0], frozenset())
        if len(bindings) > 1:
            return UnknownReason.SEVERAL_BINDINGS
        if bindings:
            return self.bound_to(next(iter(bindings)), path[1:], followed)
        if self.module.top_level.has_wildcard_import:
            return UnknownReason.WILDCARD_IMPORT
        return UnknownReason.MEMBER_NOT_FOUND

    def bound_to(
        self,
        binding: NameBinding,
        attributes: tuple[str, ...],
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        """
        :param binding: What the first name of a dotted name is bound to.
        :param attributes: The names after it.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What the dotted name refers to.
        """
        if isinstance(binding, ImportedBinding):
            return self.imports.imported(
                binding.path.attribute(attributes), self.module.file, followed
            )
        if not isinstance(binding, DefinitionBinding):
            return UnknownReason.VALUE_WITHOUT_RECORD
        if not attributes:
            return NameTarget(
                binding.path.qualified_name(self.module.name), self.module.file
            )
        class_scope = self.module.classes.get(binding.path)
        if class_scope is None:
            return UnknownReason.ATTRIBUTE_OF_VALUE
        members = class_scope.bindings.get(attributes[0], frozenset())
        if len(members) > 1:
            return UnknownReason.SEVERAL_BINDINGS
        if not members:
            return UnknownReason.MEMBER_NOT_FOUND
        return self.bound_to(next(iter(members)), attributes[1:], followed)


# %% names across a commit


@dataclass(frozen=True)
class CommitImportResolver(ImportResolver):
    """
    Follows imports through the modules of a commit, taking the path of any other module
    at its word.
    """

    modules: Mapping[str, tuple[ModuleScopes, ...]]
    """
    The modules under a declared import root, by dotted path.
    """

    files: Mapping[PurePosixPath, ModuleScopes]
    """
    Every module of the commit, by file.
    """

    undeclared: frozenset[str] = frozenset()
    """
    The dotted paths of the modules outside every declared import root.
    """

    unreadable: Mapping[str, PurePosixPath] = field(default_factory=dict)
    """
    The files that are not valid Python, by dotted path.
    """

    def imported(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        step = FollowedImport(importer, path)
        if step in followed:
            return UnknownReason.MEMBER_NOT_FOUND
        followed |= {step}
        if path.level:
            return self.imported_relatively(path, importer, followed)
        for length in range(len(path.parts), 0, -1):
            name = QualifiedNamePart.SEPARATOR.join(path.parts[:length])
            if name in self.unreadable:
                return UnknownReason.UNREADABLE_MODULE
            found = self.modules.get(name, ())
            if len(found) > 1:
                return UnknownReason.SEVERAL_MODULES
            if found:
                return self.within(found[0], path.parts[length:], followed)
        return self.imported_from_outside(path)

    def imported_relatively(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport],
    ) -> Resolution:
        """
        :param path: A path starting with dots.
        :param importer: The file importing it.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What it refers to, looked up from the importer's directory.
        """
        if path.level > len(importer.parents):
            return UnknownReason.MODULE_NOT_FOUND
        directory = importer.parents[path.level - 1]
        unreadable = set(self.unreadable.values())
        for length in range(len(path.parts), -1, -1):
            module = directory.joinpath(*path.parts[:length])
            candidates = [module / PythonFileName.PACKAGE_INITIALIZER]
            if length:
                candidates.append(module.with_name(f"{module.name}{FileSuffix.PYTHON}"))
            for candidate in candidates:
                if candidate in unreadable:
                    return UnknownReason.UNREADABLE_MODULE
                if candidate in self.files:
                    return self.within(
                        self.files[candidate], path.parts[length:], followed
                    )
        return UnknownReason.MODULE_NOT_FOUND

    def within(
        self,
        module: ModuleScopes,
        names: tuple[str, ...],
        followed: frozenset[FollowedImport],
    ) -> Resolution:
        """
        :param module: A module of the commit.
        :param names: Names read from it, each from the one before.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What the last of them refers to, the module itself without any.
        """
        if not names:
            return NameTarget(module.name, module.file)
        names_a_module = len(names) > 1 and names[0] not in module.top_level.bindings
        if names_a_module and not module.top_level.has_wildcard_import:
            return UnknownReason.MODULE_NOT_FOUND
        return ModuleResolver(module, self).member(names, followed)

    def imported_from_outside(self, path: ImportPath) -> Resolution:
        """
        :param path: An absolute path no module under a declared import root has.
        :return: The path itself, unless the commit may hold the module.
        """
        package = path.parts[0]
        if package in sys.stdlib_module_names:
            return NameTarget(str(path))
        if package in self.undeclared_packages:
            return UnknownReason.UNDECLARED_IMPORT_ROOT
        if str(path) in self.namespace_packages:
            return NameTarget(str(path))
        if package in self.packages:
            return UnknownReason.MODULE_NOT_FOUND
        return NameTarget(str(path))

    @cached_property
    def packages(self) -> frozenset[str]:
        """
        The first name of the dotted path of every module under a declared import root.
        """
        return self.first_names(self.modules)

    @cached_property
    def namespace_packages(self) -> frozenset[str]:
        """
        The dotted path of every directory between an import root and a module, which
        is a package though no file of its own defines it.
        """
        return frozenset(
            QualifiedNamePart.SEPARATOR.join(parts[:length])
            for name in self.modules
            for parts in [name.split(QualifiedNamePart.SEPARATOR)]
            for length in range(1, len(parts))
        )

    @cached_property
    def undeclared_packages(self) -> frozenset[str]:
        """
        The first name of the dotted path of every module outside them.
        """
        return self.first_names(self.undeclared)

    @staticmethod
    def first_names(dotted_paths: Iterable[str]) -> frozenset[str]:
        """
        :param dotted_paths: Dotted paths.
        :return: The name each starts with.
        """
        return frozenset(
            path.partition(QualifiedNamePart.SEPARATOR)[0] for path in dotted_paths
        )
