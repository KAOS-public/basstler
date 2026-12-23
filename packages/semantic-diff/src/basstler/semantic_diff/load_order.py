"""
Which files an import runs, and in which order what they do beyond defining names
happens.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.code_catalogue.references import UnknownReason
from basstler.code_catalogue.scopes import ImportPath
from basstler.semantic_diff.import_effects import ImportEffects
from basstler.semantic_diff.project_version import ProjectVersion
from basstler.semantic_diff.units import SourceUnit, UnitKind

LOUD_LIBRARIES = frozenset({"antigravity", "this", "idlelib", "turtledemo", "readline"})
"""
The standard library's modules that do something on import.
"""

# %% what one import runs


@dataclass(frozen=True)
class LoadedModules:
    """
    The modules an import statement runs.
    """

    files: tuple[PurePosixPath, ...] = ()
    """
    Those of the project, each package before what it holds.
    """

    libraries: tuple[str, ...] = ()
    """
    The dotted paths of those outside it.
    """

    unfollowed: tuple[str, ...] = ()
    """
    The dotted paths that may lead into the project, though not where.
    """


@dataclass(frozen=True)
class LoudEvent:
    """
    Something that happens on import beyond defining names.
    """

    source: str
    """
    The file it is in, or the library doing it.
    """

    code: tuple[str, ...] = ()
    """
    The code doing it.
    """


# %% the order of what happens


@dataclass(frozen=True, eq=False)
class LoadOrder:
    """
    Follows the imports of one commit as running them does.
    """

    version: ProjectVersion
    """
    The commit.
    """

    effects: ImportEffects
    """
    Decides which code does more than define names.
    """

    known_libraries: frozenset[str]
    """
    The libraries the project already lives with, whose effects a further import does
    not add.
    """

    events_by_file: dict[PurePosixPath, tuple[LoudEvent, ...]] = field(
        default_factory=dict
    )
    """
    :meth:`events_of` each file asked for so far.
    """

    @classmethod
    def libraries_of(cls, version: ProjectVersion) -> frozenset[str]:
        """
        :param version: A commit.
        :return: The libraries some file of it imports at its top level.
        """
        return frozenset(
            alias_path.partition(".")[0]
            for module in version.modules.values()
            for node in module.source.tree.body
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias_path in (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            if alias_path
        )

    def modules_run(
        self, node: ast.Import | ast.ImportFrom, importer: PurePosixPath
    ) -> LoadedModules:
        """
        :param node: An import statement.
        :param importer: The file holding it.
        :return: The modules it runs.
        """
        paths: list[tuple[ImportPath, int]] = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = tuple(alias.name.split("."))
                paths.append((ImportPath(parts), len(parts)))
        else:
            module = tuple(node.module.split(".")) if node.module else ()
            paths += [
                (ImportPath((*module, alias.name), node.level), len(module))
                for alias in node.names
            ]
        files: list[PurePosixPath] = []
        libraries: list[str] = []
        unfollowed: list[str] = []
        for path, module_length in paths:
            is_known = True
            found_any = False
            for length in range(1 if not path.level else 0, len(path.parts) + 1):
                found = self.version.reader.resolver.module_at(path, importer, length)
                if isinstance(found, UnknownReason):
                    is_known = False
                elif found is not None:
                    found_any = True
                    files.append(found.file)
            if found_any:
                continue
            dotted = ".".join(path.parts[:module_length])
            if path.level or not is_known:
                unfollowed.append(dotted)
            elif self.version.may_be_own(path, importer):
                files += self.version.files_at(path, importer, module_length)
                unfollowed += [dotted, ".".join(path.parts)]
            else:
                libraries.append(dotted)
        return LoadedModules(
            tuple(dict.fromkeys(self.with_packages(files))),
            tuple(dict.fromkeys(libraries)),
            tuple(dict.fromkeys(unfollowed)),
        )

    def with_packages(self, files: Iterable[PurePosixPath]) -> Iterator[PurePosixPath]:
        """
        :param files: Files of the project.
        :return: Each after the initializers of the packages holding it.
        """
        for file in files:
            for directory in reversed(file.parents):
                initializer = directory / PythonFileName.PACKAGE_INITIALIZER
                if initializer in self.version.modules:
                    yield initializer
            yield file

    def is_loud_library(self, path: str) -> bool:
        """
        :param path: The dotted path of a module outside the project.
        :return: Whether importing it may do more than define names: it is one of
            :data:`LOUD_LIBRARIES`, or neither in the standard library nor imported by
            the project already.
        """
        package = path.partition(".")[0]
        if package in LOUD_LIBRARIES:
            return True
        return not (
            package in sys.stdlib_module_names or package in self.known_libraries
        )

    def events_of(
        self, file: PurePosixPath, running: frozenset[PurePosixPath] = frozenset()
    ) -> tuple[LoudEvent, ...]:
        """
        :param file: A file of the project.
        :param running: The files whose import led here, so a cycle ends.
        :return: What happens when it is the first file imported, in order.
        """
        if file in self.events_by_file:
            return self.events_by_file[file]
        if file in running:
            return ()
        events: dict[LoudEvent, None] = {}
        for unit in self.version.units_of(file).members_of(""):
            for event in self.events_of_unit(unit, running | {file}):
                events.setdefault(event)
        self.events_by_file[file] = tuple(events)
        return self.events_by_file[file]

    def events_of_unit(
        self, unit: SourceUnit, running: frozenset[PurePosixPath]
    ) -> tuple[LoudEvent, ...]:
        """
        :param unit: A unit at the top level of a file.
        :param running: As :meth:`events_of`.
        :return: What happens when it runs, in order.
        """
        if unit.key.kind is UnitKind.IMPORT:
            return self.events_of_import(unit, running)
        if self.effects.is_quiet(unit):
            return ()
        return (LoudEvent(unit.file.as_posix(), unit.stripped_lines),)

    def events_of_import(
        self, unit: SourceUnit, running: frozenset[PurePosixPath] = frozenset()
    ) -> tuple[LoudEvent, ...]:
        """
        :param unit: An import statement.
        :param running: As :meth:`events_of`.
        :return: What happens when it runs, in order.
        """
        return self.events_of_statement(unit.nodes[0], unit.file, running)

    def events_of_statement(
        self,
        node: ast.Import | ast.ImportFrom,
        importer: PurePosixPath,
        running: frozenset[PurePosixPath] = frozenset(),
    ) -> tuple[LoudEvent, ...]:
        """
        :param node: An import statement, which no file needs to hold.
        :param importer: The file it is run in.
        :param running: As :meth:`events_of`.
        :return: What happens when it runs, in order.
        """
        loaded = self.modules_run(node, importer)
        events = [
            event for file in loaded.files for event in self.events_of(file, running)
        ]
        events += [
            LoudEvent(library)
            for library in loaded.libraries
            if self.is_loud_library(library)
        ]
        events += [LoudEvent(path) for path in loaded.unfollowed]
        return tuple(events)

    # which file runs which

    @cached_property
    def files_run_directly(self) -> dict[PurePosixPath, tuple[PurePosixPath, ...]]:
        """
        The project's files each file's own imports run, those in a function aside.
        """
        return {
            file: tuple(
                dict.fromkeys(
                    loaded
                    for node in module.scope_reader.own_statements(
                        module.source.tree.body
                    )
                    if isinstance(node, (ast.Import, ast.ImportFrom))
                    for loaded in self.modules_run(node, file).files
                )
            )
            for file, module in self.version.modules.items()
        }

    def leads_to(self, start: PurePosixPath, target: PurePosixPath) -> bool:
        """
        :param start: A file of the project.
        :param target: Another.
        :return: Whether importing the first runs the second.
        """
        pending = [start]
        seen: set[PurePosixPath] = set()
        while pending:
            file = pending.pop()
            if file == target:
                return True
            if file in seen:
                continue
            seen.add(file)
            pending += self.files_run_directly.get(file, ())
        return False
