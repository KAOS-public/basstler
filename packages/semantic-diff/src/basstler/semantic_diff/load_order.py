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
from basstler.semantic_diff.units import UnitKind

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

    steps_by_file: dict[PurePosixPath, tuple[LoadedModules | LoudEvent, ...]] = field(
        default_factory=dict
    )
    """
    :meth:`steps_of` each file asked for so far.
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

    def steps_of(self, file: PurePosixPath) -> tuple[LoadedModules | LoudEvent, ...]:
        """
        :param file: A file of the project.
        :return: What running it does beyond defining names, in order: the modules each
            of its imports runs, and its own code that is not quiet.
        """
        if file not in self.steps_by_file:
            self.steps_by_file[file] = tuple(
                self.modules_run(unit.nodes[0], file)
                if unit.key.kind is UnitKind.IMPORT
                else LoudEvent(file.as_posix(), unit.stripped_lines)
                for unit in self.version.units_of(file).members_of("")
                if unit.key.kind is UnitKind.IMPORT or not self.effects.is_quiet(unit)
            )
        return self.steps_by_file[file]

    def events_of(
        self, nodes: Iterable[ast.Import | ast.ImportFrom], importer: PurePosixPath
    ) -> tuple[LoudEvent, ...]:
        """
        :param nodes: Import statements, which no file needs to hold.
        :param importer: The file they are run in, in this order.
        :return: What happens when they run beyond defining names, in order: each file
            runs once, and that file and its packages are running already.
        """
        started = set(self.with_packages([importer]))
        events: dict[LoudEvent, None] = {}
        for node in nodes:
            self.run(self.modules_run(node, importer), started, events)
        return tuple(events)

    def run(
        self,
        loaded: LoadedModules,
        started: set[PurePosixPath],
        events: dict[LoudEvent, None],
    ) -> None:
        """
        :param loaded: The modules an import runs.
        :param started: The files that ran or are running, added to.
        :param events: Collects what happens.
        """
        for file in loaded.files:
            if file in started:
                continue
            started.add(file)
            for step in self.steps_of(file):
                if isinstance(step, LoadedModules):
                    self.run(step, started, events)
                else:
                    events.setdefault(step)
        for library in loaded.libraries:
            if self.is_loud_library(library):
                events.setdefault(LoudEvent(library))
        for path in loaded.unfollowed:
            events.setdefault(LoudEvent(path))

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
