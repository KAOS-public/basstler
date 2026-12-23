"""
What a name in a Python file refers to, decided from the source of its commit alone.
"""

from __future__ import annotations

import ast
import builtins
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath
from types import UnionType

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.references import UnknownReason
from basstler.code_catalogue.scopes import (
    DefinitionBinding,
    FunctionBinding,
    ImportedBinding,
    ImportPath,
    LocalPath,
    NameBinding,
    NameReading,
    NameUse,
    QualifiedNamePart,
    Scope,
    ScopeKind,
    ValueBinding,
    WILDCARD,
)
from basstler.locations import FileSuffix

BUILTINS = "builtins"
"""
The module defining the names every file may use without importing them.
"""

MODULE_ATTRIBUTES = frozenset(
    (
        "__annotations__",
        "__builtins__",
        "__cached__",
        "__doc__",
        "__file__",
        "__loader__",
        "__name__",
        "__package__",
        "__path__",
        "__spec__",
    )
)
"""
The names Python binds in every module itself.
"""

BUILTIN_NAMES = frozenset(dir(builtins)) - MODULE_ATTRIBUTES
"""
The names it defines that a file sees.
"""

TYPING_MODULES = ("typing", "typing_extensions")
"""
The modules defining the special forms of annotations, the second those of later
versions of Python too.
"""

LITERAL_TYPES = {
    ast.Dict: dict,
    ast.DictComp: dict,
    ast.JoinedStr: str,
    ast.List: list,
    ast.ListComp: list,
    ast.Set: set,
    ast.SetComp: set,
    ast.Tuple: tuple,
}
"""
The type of the value each expression with a syntax of its own makes.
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

    stands_for: NameTarget | UnknownReason | None = None
    """
    For a value a module assigns, what it is another name for, its type when it is
    written as a literal or a union, or why that is unknown; ``None`` for anything else.
    """

    @property
    def meaning(self) -> Resolution:
        """
        What it is in the end, every alias followed.
        """
        if self.stands_for is None:
            return self
        if isinstance(self.stands_for, UnknownReason):
            return self.stands_for
        return self.stands_for.meaning

    @property
    def is_standard(self) -> bool:
        """
        Whether the standard library or :mod:`typing_extensions` defines it.
        """
        package = self.qualified_name.partition(QualifiedNamePart.SEPARATOR)[0]
        return self.file is None and (
            package in sys.stdlib_module_names or package in TYPING_MODULES
        )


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

    @property
    def is_package(self) -> bool:
        """
        Whether the file is a package's initializer, so modules can lie in it.
        """
        return self.file.name == PythonFileName.PACKAGE_INITIALIZER


# %% following imports


@dataclass(frozen=True)
class FollowedImport:
    """
    An import of one file, or a value it assigns.
    """

    importer: PurePosixPath
    """
    The file importing it.
    """

    path: ImportPath
    """
    What it names; for a value its own path in the file, without a module.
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

    @abstractmethod
    def may_be_bound_by_wildcard(self, name: str, module: ModuleScopes) -> bool:
        """
        :param name: A name.
        :param module: A module.
        :return: Whether an ``import *`` in the module may bind the name.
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

    def may_be_bound_by_wildcard(self, name: str, module: ModuleScopes) -> bool:
        return module.top_level.has_wildcard_import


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

    wildcard_answers: dict[str, bool] = field(default_factory=dict)
    """
    Whether an ``import *`` of that file may bind each name asked for.
    """

    def imported(
        self,
        path: ImportPath,
        importer: PurePosixPath,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        if path not in self.answers:
            self.answers[path] = self.resolver.imported(path, importer)
        return self.answers[path]

    def may_be_bound_by_wildcard(self, name: str, module: ModuleScopes) -> bool:
        if name not in self.wildcard_answers:
            self.wildcard_answers[name] = self.resolver.may_be_bound_by_wildcard(
                name, module
            )
        return self.wildcard_answers[name]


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
        self,
        path: tuple[str, ...],
        scopes: tuple[Scope, ...] = (),
        reading: NameReading | None = None,
        followed: frozenset[FollowedImport] = frozenset(),
    ) -> Resolution:
        """
        :param path: A dotted name in the module, split at its dots.
        :param scopes: The scopes seen from where it is, innermost first, without the
            module's top level.
        :param reading: The place its first name is read at, ``None`` to read it once
            every scope has bound its names.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What it refers to.
        """
        visible = (*scopes, self.module.top_level)
        name = path[0]
        if self.is_changed_in_class(path, scopes):
            return UnknownReason.PRIVATE_NAME
        for position, scope in enumerate(visible):
            bindings = scope.bindings.get(name)
            if bindings is None:
                continue
            if len(bindings) > 1:
                return self.bound_to_several(bindings, path[1:])
            if scope is self.module.top_level and self.may_be_replaced(name):
                return UnknownReason.WILDCARD_IMPORT
            binding = next(iter(bindings))
            is_early = (
                reading is not None
                and position < len(visible) - reading.finished_scopes
                and reading.precedes(binding)
            )
            if is_early and reading.use is NameUse.IMMEDIATE:
                if scope.kind is ScopeKind.FUNCTION:
                    return UnknownReason.NAME_NOT_BOUND
                continue
            may_be_hidden = (
                is_early
                or scope.kind is ScopeKind.CLASS
                or name in scope.conditional_names
            )
            if may_be_hidden and self.is_bound_outside(name, visible[position + 1 :]):
                return UnknownReason.SEVERAL_BINDINGS
            return self.bound_to(binding, path[1:], followed)
        if self.module.top_level.has_wildcard_import:
            return UnknownReason.WILDCARD_IMPORT
        if name in BUILTIN_NAMES:
            return NameTarget(QualifiedNamePart.SEPARATOR.join((BUILTINS, *path)))
        if name in MODULE_ATTRIBUTES:
            return UnknownReason.VALUE_WITHOUT_RECORD
        return UnknownReason.NAME_NOT_BOUND

    def may_be_replaced(self, name: str) -> bool:
        """
        :param name: A name the module binds.
        :return: Whether an ``import *`` below may bind it again.
        """
        return (
            name in self.module.top_level.names_above_wildcard
            and self.imports.may_be_bound_by_wildcard(name, self.module)
        )

    @staticmethod
    def is_changed_in_class(path: tuple[str, ...], scopes: tuple[Scope, ...]) -> bool:
        """
        :param path: A dotted name.
        :param scopes: The scopes seen from where it is, without the module's top level.
        :return: Whether a class around it may change one of its names.
        """
        return any(
            scope.kind is not ScopeKind.TYPE_PARAMETERS for scope in scopes
        ) and any(QualifiedNamePart.is_private(name) for name in path)

    @staticmethod
    def is_bound_outside(name: str, scopes: tuple[Scope, ...]) -> bool:
        """
        :param name: A name a class body binds.
        :param scopes: The scopes around the class body.
        :return: Whether the name means something else before the class body binds it.
        """
        return name in BUILTIN_NAMES or any(name in scope.bindings for scope in scopes)

    @staticmethod
    def bound_to_several(
        bindings: frozenset[NameBinding], attributes: tuple[str, ...]
    ) -> UnknownReason:
        """
        :param bindings: Everything the first name of a dotted name is bound to.
        :param attributes: The names after it.
        :return: Why the dotted name is unknown.
        """
        if attributes and all(
            isinstance(binding, FunctionBinding) for binding in bindings
        ):
            return UnknownReason.ATTRIBUTE_OF_VALUE
        return UnknownReason.SEVERAL_BINDINGS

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
            return self.bound_to_several(bindings, path[1:])
        if bindings and self.may_be_replaced(path[0]):
            return UnknownReason.WILDCARD_IMPORT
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
                binding.path.qualified_name(self.module.name),
                self.module.file,
                self.assigned_meaning(binding, followed)
                if isinstance(binding, ValueBinding)
                else None,
            )
        class_scope = self.module.classes.get(binding.path)
        if class_scope is None:
            return UnknownReason.ATTRIBUTE_OF_VALUE
        if QualifiedNamePart.is_private(attributes[0]):
            return UnknownReason.PRIVATE_NAME
        members = class_scope.bindings.get(attributes[0], frozenset())
        if len(members) > 1:
            return self.bound_to_several(members, attributes[1:])
        if not members:
            return UnknownReason.MEMBER_NOT_FOUND
        return self.bound_to(next(iter(members)), attributes[1:], followed)

    def assigned_meaning(
        self, binding: ValueBinding, followed: frozenset[FollowedImport]
    ) -> Resolution:
        """
        :param binding: A value the module assigns.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: As :attr:`NameTarget.stands_for`; for a special form of an annotation
            made by a call, such as a type variable, the function called.
        """
        step = FollowedImport(self.module.file, ImportPath(binding.path.parts))
        if step in followed:
            return UnknownReason.NOT_A_NAME
        followed |= {step}
        value = binding.value
        literal_type = (
            type(value.value)
            if isinstance(value, ast.Constant)
            else LITERAL_TYPES.get(type(value))
        )
        if literal_type is not None:
            return NameTarget(f"{BUILTINS}.{literal_type.__name__}")
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
            return NameTarget(f"{UnionType.__module__}.{UnionType.__qualname__}")
        is_called = isinstance(value, ast.Call)
        if is_called:
            value = value.func
        path = ParsedSource.dotted_path(
            value.value if isinstance(value, ast.Subscript) else value
        )
        if path is None:
            return UnknownReason.NOT_A_NAME
        named = self.referred_to(path, followed=followed)
        if is_called and not (
            isinstance(named, NameTarget)
            and named.qualified_name.rpartition(".")[0] in TYPING_MODULES
        ):
            return UnknownReason.NOT_A_NAME
        return named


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
    The Python files that cannot be read, by dotted path.
    """

    possible: frozenset[str] = frozenset()
    """
    The dotted paths that may reach a file of the commit though no project file declares
    them.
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
        if path.level > len(importer.parents):
            return UnknownReason.MODULE_NOT_FOUND
        if self.is_standard_module_too(path, importer):
            return UnknownReason.STANDARD_MODULE_TOO
        module = self.module_at(path, importer, path.module_length)
        for length, name in enumerate(
            path.parts[path.module_length :], path.module_length
        ):
            if isinstance(module, UnknownReason):
                return module
            submodule = self.module_at(path, importer, length + 1)
            if module is None:
                module = submodule
                continue
            attribute = PackageAttribute(self, module, name, submodule)
            if attribute.is_from_package:
                return self.within(module, path.parts[length:], followed)
            module = attribute.module
        if isinstance(module, UnknownReason):
            return module
        if module is not None:
            return NameTarget(module.name, module.file)
        if path.level:
            return UnknownReason.MODULE_NOT_FOUND
        return self.imported_from_outside(path)

    def is_standard_module_too(self, path: ImportPath, importer: PurePosixPath) -> bool:
        """
        :param path: What an import names.
        :param importer: The file importing it.
        :return: Whether it starts at a module of the standard library's name that the
            commit holds too, under an import root or beside a script.
        """
        package = path.parts[0] if path.parts else ""
        if path.level or package not in sys.stdlib_module_names:
            return False
        is_script = self.files[importer].name in self.undeclared
        return package in self.packages or (
            is_script
            and self.module_in(importer.parent / package, is_package=False) is not None
        )

    def module_at(
        self, path: ImportPath, importer: PurePosixPath, length: int
    ) -> ModuleScopes | UnknownReason | None:
        """
        :param path: What an import names.
        :param importer: The file importing it.
        :param length: How many of the path's parts name the module; none for the
            package a relative path starts from.
        :return: The commit's module of that path, why it is unknown, or ``None`` when
            no file of the commit is it.
        """
        if path.level:
            return self.module_in(
                importer.parents[path.level - 1].joinpath(*path.parts[:length]),
                is_package=not length,
            )
        name = QualifiedNamePart.SEPARATOR.join(path.parts[:length])
        if name in self.unreadable:
            return UnknownReason.UNREADABLE_MODULE
        found = self.modules.get(name, ())
        if len(found) > 1:
            return UnknownReason.SEVERAL_MODULES
        return found[0] if found else None

    def module_in(
        self, location: PurePosixPath, is_package: bool
    ) -> ModuleScopes | UnknownReason | None:
        """
        :param location: A module's file without its suffix, or a package's directory.
        :param is_package: Whether it can only be a package.
        :return: As :meth:`module_at`.
        """
        candidates = [location / PythonFileName.PACKAGE_INITIALIZER]
        if not is_package:
            candidates.append(location.with_name(f"{location.name}{FileSuffix.PYTHON}"))
        for candidate in candidates:
            if candidate in self.unreadable_files:
                return UnknownReason.UNREADABLE_MODULE
            if candidate in self.files:
                return self.files[candidate]
        return None

    def may_be_bound_by_wildcard(
        self,
        name: str,
        module: ModuleScopes,
        seen: frozenset[PurePosixPath] = frozenset(),
    ) -> bool:
        """
        :param seen: The files already looked at, so a cycle ends.
        """
        if module.file in seen:
            return False
        for binding in module.top_level.bindings.get(WILDCARD, ()):
            if not isinstance(binding, ImportedBinding):
                continue
            path = binding.path
            source = (
                self.module_at(path, module.file, len(path.parts))
                if path.level <= len(module.file.parents)
                else None
            )
            if (
                not isinstance(source, ModuleScopes)
                or name in source.top_level.bindings
                or self.holds_in(source, name)
                or self.may_be_bound_by_wildcard(name, source, seen | {module.file})
            ):
                return True
        return False

    def holds_in(self, package: ModuleScopes, name: str) -> bool:
        """
        :param package: A module of the commit.
        :param name: A name.
        :return: Whether it is a package with a module or directory of that name.
        """
        location = package.file.parent / name
        return package.is_package and (
            location in self.directories
            or self.module_in(location, is_package=False) is not None
        )

    @cached_property
    def unreadable_files(self) -> frozenset[PurePosixPath]:
        """
        The files among :attr:`unreadable`.
        """
        return frozenset(self.unreadable.values())

    def within(
        self,
        module: ModuleScopes,
        names: tuple[str, ...],
        followed: frozenset[FollowedImport],
    ) -> Resolution:
        """
        :param module: A module of the commit.
        :param names: Names read from it, each from the one before, at least one.
        :param followed: As :meth:`ImportResolver.imported`.
        :return: What the last of them refers to.
        """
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
        if any(
            QualifiedNamePart.SEPARATOR.join(path.parts[:length]) in self.possible
            for length in range(2, len(path.parts) + 1)
        ):
            return UnknownReason.UNDECLARED_IMPORT_ROOT
        if package in sys.stdlib_module_names:
            return NameTarget(str(path))
        if package in self.undeclared_packages or package in self.possible:
            return UnknownReason.UNDECLARED_IMPORT_ROOT
        if str(path) in self.namespace_packages:
            return NameTarget(str(path))
        if package in self.packages:
            return UnknownReason.MODULE_NOT_FOUND
        return NameTarget(str(path))

    @cached_property
    def directories(self) -> frozenset[PurePosixPath]:
        """
        Every directory holding a module of the commit, at any depth.
        """
        return frozenset(parent for file in self.files for parent in file.parents)

    @cached_property
    def packages(self) -> frozenset[str]:
        """
        The first name of the dotted path of every module under a declared import root.
        """
        return self.first_names(self.modules)

    @cached_property
    def namespace_packages(self) -> frozenset[str]:
        """
        The dotted path of every directory between an import root and a module, which is
        a package though no file of its own defines it.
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


# %% a package's names and its modules


@dataclass(frozen=True)
class PackageAttribute:
    """
    A name read from a module, which its file may bind and a module in it may have.
    """

    resolver: CommitImportResolver
    """
    What finds the commit's modules.
    """

    package: ModuleScopes
    """
    The module it is read from.
    """

    name: str
    """
    The name.
    """

    submodule: ModuleScopes | UnknownReason | None
    """
    The module of that name in the package, why it is unknown, or ``None`` without one.
    """

    @property
    def is_from_package(self) -> bool:
        """
        Whether what the package's file binds decides it, which importing the module of
        the same name later does not replace.
        """
        if not self.package.is_package or self.submodule is None:
            return not self.is_namespace_package
        return (
            len(self.bindings) == 1
            and not self.binds_only_submodule
            and self.loads_submodule_before_binding
        )

    @property
    def module(self) -> ModuleScopes | UnknownReason | None:
        """
        The module it is when :attr:`is_from_package` does not hold, or why that is
        unknown; ``None`` for a directory of modules without a file of its own.
        """
        if self.bindings and not self.binds_only_submodule:
            return UnknownReason.SEVERAL_BINDINGS
        if not self.bindings and self.resolver.may_be_bound_by_wildcard(
            self.name, self.package
        ):
            return UnknownReason.WILDCARD_IMPORT
        return self.submodule

    @property
    def is_namespace_package(self) -> bool:
        """
        Whether it can only be a directory of modules without a file of its own.
        """
        return not self.bindings and self.resolver.holds_in(self.package, self.name)

    @property
    def bindings(self) -> frozenset[NameBinding]:
        """
        What the package's file binds the name to.
        """
        return self.package.top_level.bindings.get(self.name, frozenset())

    @property
    def binds_only_submodule(self) -> bool:
        """
        Whether every binding is an import of the module of that name.
        """
        return all(
            isinstance(binding, ImportedBinding)
            and self.is_submodule(binding.path, len(binding.path.parts))
            for binding in self.bindings
        )

    @property
    def loads_submodule_before_binding(self) -> bool:
        """
        Whether every binding is an import from the module of that name, or from one in
        it, and always runs.
        """
        return self.name not in self.package.top_level.conditional_names and all(
            isinstance(binding, ImportedBinding)
            and any(
                self.is_submodule(binding.path, length)
                for length in range(1, binding.path.module_length + 1)
            )
            for binding in self.bindings
        )

    def is_submodule(self, path: ImportPath, length: int) -> bool:
        """
        :param path: What an import of the package's file names.
        :param length: How many of its parts to read.
        :return: Whether they name the module of the name.
        """
        return (
            path.level <= len(self.package.file.parents)
            and self.resolver.module_at(path, self.package.file, length)
            is self.submodule
        )
