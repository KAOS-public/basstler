"""
Code of the head still reading a name that a file of the project no longer has.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.scopes import ImportPath
from basstler.locations import FileSuffix
from basstler.semantic_diff.commit_pair import CommitPair
from basstler.semantic_diff.project_version import FileVariable, ProjectVersion
from basstler.semantic_diff.residue import LinesLeft
from basstler.semantic_diff.text_names import WholeFileReach
from basstler.semantic_diff.units import SourceUnit
from basstler.semantic_diff.verdicts import (
    ReadingReason,
    UnitComparison,
    Verdict,
)

# %% places reading a name of another file


@dataclass(frozen=True)
class OutsideRead:
    """
    A place in a file reading something it imports.
    """

    path: ImportPath
    """
    What it reads.
    """

    lines: range
    """
    The lines it is on.
    """

    @classmethod
    def all_in(cls, tree: ast.AST) -> Iterator[OutsideRead]:
        """
        :param tree: A file.
        :return: Every imported path in it, and every attribute read from an imported
            name wherever the import stands.
        """
        paths: dict[str, set[ImportPath]] = defaultdict(set)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for alias in node.names:
                path = cls.imported_path(node, alias)
                yield cls(path, cls.lines_of(alias))
                if isinstance(node, ast.Import) and alias.asname is None:
                    paths[path.parts[0]].add(ImportPath(path.parts[:1]))
                    continue
                paths[alias.asname or alias.name].add(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            for first, *rest in filter(None, [ParsedSource.dotted_path(node)]):
                for path in paths.get(first, ()):
                    yield cls(path.attribute(tuple(rest)), cls.lines_of(node))

    @staticmethod
    def imported_path(
        node: ast.Import | ast.ImportFrom, alias: ast.alias
    ) -> ImportPath:
        """
        :param node: An import statement.
        :param alias: A name in it.
        :return: What the name is imported from.
        """
        if isinstance(node, ast.Import):
            return ImportPath(tuple(alias.name.split(".")))
        module = tuple(node.module.split(".")) if node.module else ()
        return ImportPath((*module, alias.name), node.level)

    @staticmethod
    def lines_of(node: ast.expr | ast.alias) -> range:
        """
        :param node: A part of the source.
        :return: Its lines.
        """
        return range(node.lineno, node.end_lineno + 1)


# %% names no longer there


@dataclass(frozen=True, eq=False)
class LostNames:
    """
    Finds what the head still reads though only the base has it.
    """

    pair: CommitPair
    """
    The commits.
    """

    @cached_property
    def former_paths(self) -> dict[PurePosixPath, PurePosixPath]:
        """
        The path in the base of each Python file that moved, by its new one.
        """
        return {head: base for base, head in self.pair.moved_files.items()}

    @staticmethod
    def has(version: ProjectVersion, name: FileVariable) -> bool:
        """
        :param version: A commit.
        :param name: A name of one of its files.
        :return: Whether the file may have the name.
        """
        scope = version.modules[name.file].scopes.top_level
        directory = name.file.parent
        return (
            name.name in scope.bindings
            or scope.has_wildcard_import
            or WholeFileReach.MODULE_GETTER in scope.bindings
            or name.file.name == PythonFileName.PACKAGE_INITIALIZER
            and (
                directory / f"{name.name}{FileSuffix.PYTHON}" in version.modules
                or directory / name.name / PythonFileName.PACKAGE_INITIALIZER
                in version.modules
            )
        )

    def is_lost(self, file: PurePosixPath, read: OutsideRead) -> bool:
        """
        :param file: A file of the head.
        :param read: What it reads.
        :return: Whether the base has it and the head does not.
        """
        base, head = self.pair.base.version, self.pair.head.version
        former = self.former_paths.get(file, file)
        for name in head.names_read(file, read.path):
            before = replace(name, file=self.former_paths.get(name.file, name.file))
            if (
                before.file in base.modules
                and self.has(base, before)
                and not self.has(head, name)
            ):
                return True
        return any(
            base.files_at(read.path, former, length)
            and not head.files_at(read.path, file, length)
            for length in range(1, len(read.path.parts) + 1)
        )

    def lost_in(self, file: PurePosixPath) -> dict[int, str]:
        """
        :param file: A Python file of the head.
        :return: The lines reading something lost, each with what it reads.
        """
        tree = self.pair.head.version.modules[file].source.tree
        return {
            line: str(read.path)
            for read in OutsideRead.all_in(tree)
            if self.is_lost(file, read)
            for line in read.lines
        }

    # adding them to what is decided

    def added_to(
        self, file: PurePosixPath, units: Iterable[UnitComparison]
    ) -> Iterator[UnitComparison]:
        """
        :param file: A Python file of the head.
        :param units: What is decided about its units.
        :return: The same, with every line reading something lost left to read.
        """
        lost = self.lost_in(file)
        for unit in units:
            here = self.within(unit.head, lost)
            lost = {line: name for line, name in lost.items() if line not in here}
            if set(here) <= unit.left.head:
                yield unit
                continue
            left = unit.left.joined(LinesLeft(head=frozenset(here)))
            verdict = self.verdict(here) if unit.verdict.is_proven else unit.verdict
            yield replace(unit, verdict=verdict, left=left)
        for unit in self.pair.head.version.units_of(file).units:
            here = self.within(unit, lost)
            if here:
                yield UnitComparison(
                    None, unit, self.verdict(here), LinesLeft(head=frozenset(here))
                )

    @staticmethod
    def within(unit: SourceUnit | None, lost: dict[int, str]) -> dict[int, str]:
        """
        :param unit: A unit of the head, if any.
        :param lost: Lines, each with what it reads.
        :return: Those in the unit.
        """
        if unit is None:
            return {}
        return {
            line: name
            for line, name in lost.items()
            if unit.lines.first <= line <= unit.lines.last
        }

    @staticmethod
    def verdict(lost: dict[int, str]) -> Verdict:
        """
        :param lost: Lines, each with what it reads.
        :return: That a name they read is gone.
        """
        names = ", ".join(sorted(set(lost.values())))
        return Verdict(ReadingReason.MEANING, f"{names} is no longer there")
