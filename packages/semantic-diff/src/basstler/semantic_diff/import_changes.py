"""
Which changed imports of a file change nothing for its code.
"""

from __future__ import annotations

import ast
import builtins
import importlib
import importlib.util
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.semantic_diff.commit_pair import AnalysedCommit, CommitPair
from basstler.semantic_diff.load_order import LOUD_LIBRARIES, LoudEvent
from basstler.semantic_diff.name_places import ModuleNames
from basstler.semantic_diff.project_version import (
    FileVariable,
    Referent,
    ReferentKind,
)
from basstler.semantic_diff.residue import LinesLeft
from basstler.semantic_diff.units import SourceUnit, UnitKey, UnitKind
from basstler.semantic_diff.verdicts import (
    Proof,
    ReadingReason,
    UnitComparison,
    Verdict,
)

EVERY_NAME = "*"
"""
What an import of every name of a module names.
"""

FUTURE = "__future__"
"""
The module whose import changes how the file itself is read.
"""

EXPORTS = "__all__"
"""
The value listing the names a file gives to an import of every name.
"""

NAMES_READ_BY_PYTEST = ("test", "Test", "pytest_", "setup_", "teardown_")
"""
What the names start with that pytest looks for in a file.
"""

# %% one name an import statement binds


@dataclass(frozen=True)
class ImportedPart:
    """
    One name of an import statement at the top level of a file.
    """

    unit: SourceUnit
    """
    The statement.
    """

    alias: ast.alias
    """
    The name in it.
    """

    @classmethod
    def of_units(cls, units: Iterable[SourceUnit]) -> tuple[ImportedPart, ...]:
        """
        :param units: Units of a file.
        :return: Every name their import statements bind, in order.
        """
        return tuple(
            cls(unit, alias)
            for unit in units
            if unit.key.kind is UnitKind.IMPORT
            for alias in unit.nodes[0].names
        )

    @property
    def bound_name(self) -> str:
        """
        The name the file knows it by.
        """
        if self.alias.asname:
            return self.alias.asname
        if isinstance(self.unit.nodes[0], ast.Import):
            return self.alias.name.partition(".")[0]
        return self.alias.name

    @property
    def is_dotted(self) -> bool:
        """
        Whether it loads a module inside the one whose name it binds.
        """
        return (
            isinstance(self.unit.nodes[0], ast.Import)
            and "." in self.alias.name
            and self.alias.asname is None
        )

    @property
    def statement(self) -> ast.Import | ast.ImportFrom:
        """
        A statement importing only this name.
        """
        node = self.unit.nodes[0]
        if isinstance(node, ast.Import):
            return ast.Import([self.alias])
        return ast.ImportFrom(node.module, [self.alias], node.level)

    @property
    def module_name(self) -> str:
        """
        The module as the statement writes it.
        """
        node = self.unit.nodes[0]
        if isinstance(node, ast.Import):
            return self.alias.name
        return "." * node.level + (node.module or "")

    @property
    def lines(self) -> range:
        """
        The lines naming it.
        """
        return range(self.alias.lineno, self.alias.end_lineno + 1)

    @property
    def written(self) -> tuple[str, str, str | None]:
        """
        What the source says of it, wherever it stands.
        """
        return (self.module_name, self.alias.name, self.alias.asname)


# %% the imports of one file


@dataclass(frozen=True, eq=False)
class ImportComparison:
    """
    Compares the imports at the top level of the two versions of one file.
    """

    pair: CommitPair
    """
    The commits.
    """

    base_file: PurePosixPath
    """
    The file in the base.
    """

    head_file: PurePosixPath
    """
    The file in the head.
    """

    @cached_property
    def base_units(self) -> tuple[SourceUnit, ...]:
        """
        The units at the top level of the base's file.
        """
        return self.pair.base.version.units_of(self.base_file).members_of("")

    @cached_property
    def head_units(self) -> tuple[SourceUnit, ...]:
        """
        The units at the top level of the head's file.
        """
        return self.pair.head.version.units_of(self.head_file).members_of("")

    @cached_property
    def base_parts(self) -> tuple[ImportedPart, ...]:
        """
        The names the base's imports bind.
        """
        return ImportedPart.of_units(self.base_units)

    @cached_property
    def head_parts(self) -> tuple[ImportedPart, ...]:
        """
        The names the head's imports bind.
        """
        return ImportedPart.of_units(self.head_units)

    def comparisons(self) -> tuple[UnitComparison, ...]:
        """
        :return: The import statements that differ, each with what is decided: those of
            the head, then those only the base has.
        """
        base_texts = [
            unit.stripped_lines for unit in self.import_units(self.base_units)
        ]
        head_texts = [
            unit.stripped_lines for unit in self.import_units(self.head_units)
        ]
        if base_texts == head_texts and not any(
            map(self.crossed_code, self.head_parts)
        ):
            return self.led_elsewhere()
        reasons = self.reasons
        found: list[UnitComparison] = []
        for unit in self.import_units(self.head_units):
            if unit.stripped_lines not in base_texts or self.is_disputed(
                unit, self.head_parts, reasons
            ):
                found.append(self.compared(unit, self.head_parts, reasons, True))
        for unit in self.import_units(self.base_units):
            if unit.stripped_lines not in head_texts:
                found.append(self.compared(unit, self.base_parts, reasons, False))
        return tuple(found)

    def led_elsewhere(self) -> tuple[UnitComparison, ...]:
        """
        :return: The import statements written as before whose names mean something else.
        """
        found: list[UnitComparison] = []
        for unit in self.import_units(self.head_units):
            changed = [
                part
                for part in self.head_parts
                if part.unit is unit and not self.means_the_same(part)
            ]
            if changed:
                names = ", ".join(part.bound_name for part in changed)
                lines = {line for part in changed for line in part.lines}
                found.append(
                    UnitComparison(
                        self.counterpart(unit),
                        unit,
                        Verdict(ReadingReason.MEANING, names),
                        LinesLeft(head=frozenset(lines)),
                    )
                )
        return tuple(found)

    def counterpart(self, unit: SourceUnit) -> SourceUnit | None:
        """
        :param unit: An import statement of the head.
        :return: The base's statement written the same, ``None`` when it has none.
        """
        return next(
            (
                other
                for other in self.import_units(self.base_units)
                if other.stripped_lines == unit.stripped_lines
            ),
            None,
        )

    @staticmethod
    def import_units(units: Iterable[SourceUnit]) -> list[SourceUnit]:
        """
        :param units: Units.
        :return: The import statements among them.
        """
        return [unit for unit in units if unit.key.kind is UnitKind.IMPORT]

    @staticmethod
    def is_disputed(
        unit: SourceUnit,
        parts: Iterable[ImportedPart],
        reasons: dict[ImportedPart, str],
    ) -> bool:
        """
        :param unit: An import statement.
        :param parts: The names its file imports.
        :param reasons: As :attr:`reasons`.
        :return: Whether one of its names may matter.
        """
        return any(part in reasons for part in parts if part.unit is unit)

    def compared(
        self,
        unit: SourceUnit,
        parts: Sequence[ImportedPart],
        reasons: dict[ImportedPart, str],
        is_head: bool,
    ) -> UnitComparison:
        """
        :param unit: An import statement that differs.
        :param parts: The names its file imports.
        :param reasons: As :attr:`reasons`.
        :param is_head: Whether it is the head's.
        :return: What is decided about it.
        """
        own = [part for part in parts if part.unit is unit]
        disputed = [part for part in own if part in reasons]
        base, head = (None, unit) if is_head else (unit, None)
        others = self.base_parts if is_head else self.head_parts
        if not disputed:
            comments = self.changed_comments(unit, is_head)
            if comments:
                left = LinesLeft(head=comments) if is_head else LinesLeft(base=comments)
                return UnitComparison(
                    base, head, Verdict(ReadingReason.TEXT_CHANGED), left
                )
            known = {part.bound_name for part in others}
            is_known = all(part.bound_name in known for part in own)
            changed = Proof.IMPORT_ADDED if is_head else Proof.IMPORT_REMOVED
            return UnitComparison(
                base, head, Verdict(Proof.IMPORT_SAME if is_known else changed)
            )
        lines = {line for part in disputed for line in part.lines}
        texts = {
            text.strip()
            for other in self.import_units(
                self.base_units if is_head else self.head_units
            )
            for text in other.code_lines
        }
        first = unit.first_code_line
        opening = unit.code_lines[first - unit.lines.first].strip()
        if opening not in texts:
            lines.add(first)
        lines |= self.changed_comments(unit, is_head)
        left = (
            LinesLeft(head=frozenset(lines))
            if is_head
            else LinesLeft(base=frozenset(lines))
        )
        detail = "; ".join(
            dict.fromkeys(f"{part.bound_name} {reasons[part]}" for part in disputed)
        )
        return UnitComparison(base, head, Verdict(ReadingReason.IMPORT, detail), left)

    def changed_comments(self, unit: SourceUnit, is_head: bool) -> frozenset[int]:
        """
        :param unit: An import statement.
        :param is_head: Whether it is the head's.
        :return: The lines of its comments that no import of the other version has.
        """
        own, other = (
            (self.pair.head.version, self.pair.base.version)
            if is_head
            else (self.pair.base.version, self.pair.head.version)
        )
        comments = own.units_of(unit.file).tokens.comments
        other_file = self.base_file if is_head else self.head_file
        known = {
            comment
            for each in self.import_units(
                self.base_units if is_head else self.head_units
            )
            for comment in other.units_of(other_file).comments_in(each.lines)
        }
        return frozenset(
            line
            for line in range(unit.lines.first, unit.lines.last + 1)
            if line in comments and comments[line] not in known
        )

    # what each name may matter for

    @cached_property
    def reasons(self) -> dict[ImportedPart, str]:
        """
        The names whose import may matter, with why, for both versions.
        """
        found: dict[ImportedPart, str] = {}
        for part in self.head_parts:
            reason = self.why_it_matters(part)
            if reason:
                found[part] = reason
        for part in self.base_parts:
            reason = self.why_removing_matters(part)
            if reason:
                found[part] = reason
        for part in self.head_parts:
            if part not in found and self.crossed_code(part):
                found[part] = "is on the other side of code that runs"
        stars = [part for part in self.head_parts if part.bound_name == EVERY_NAME]
        if [part.written for part in stars] != [
            part.written for part in self.base_parts if part.bound_name == EVERY_NAME
        ]:
            for part in stars:
                found.setdefault(part, "may hide what another import brings")
        for part in self.head_parts:
            if self.others_of_its_name(part, self.head_parts) != (
                self.others_of_its_name(part, self.base_parts)
            ):
                found.setdefault(part, "is one of several imports of that name")
        shared = {part.bound_name: part for part in self.head_parts}
        before = [
            shared[part.bound_name]
            for part in self.base_parts
            if part.bound_name in shared
        ]
        after = [part for part in self.head_parts if part in before]
        if self.loads(before) != self.loads(after):
            for part in after:
                found.setdefault(part, "is loaded in another order, which may matter")
        return found

    @staticmethod
    def others_of_its_name(
        part: ImportedPart, parts: Iterable[ImportedPart]
    ) -> list[tuple[str, str, str | None]]:
        """
        :param part: A name an import binds.
        :param parts: Every name one version of the file imports.
        :return: What each import of that name says when there are several, in order.
        """
        found = [
            other.written for other in parts if other.bound_name == part.bound_name
        ]
        return found if len(found) > 1 else []

    def crossed_code(self, part: ImportedPart) -> bool:
        """
        :param part: A name the head imports.
        :return: Whether the base imports it as well, with other code before it.
        """
        before = next(
            (other for other in self.base_parts if other.written == part.written), None
        )
        if before is None:
            return False
        shared = self.code_keys(self.base_units) & self.code_keys(self.head_units)
        return shared & self.code_keys(self.base_units, before.unit) != (
            shared & self.code_keys(self.head_units, part.unit)
        )

    @staticmethod
    def code_keys(
        units: Iterable[SourceUnit], end: SourceUnit | None = None
    ) -> frozenset[UnitKey]:
        """
        :param units: The units at the top level of a file.
        :param end: The unit to stop at, ``None`` for all.
        :return: What tells apart those before it that are neither imports, comments nor
            documentation.
        """
        plain = (UnitKind.IMPORT, UnitKind.COMMENT, UnitKind.DESCRIPTION)
        return frozenset(
            unit.key
            for unit in units
            if unit.key.kind not in plain
            and (end is None or unit.lines.first < end.lines.first)
        )

    def loads(self, parts: Iterable[ImportedPart]) -> tuple[LoudEvent, ...]:
        """
        :param parts: Names, in the order they are imported.
        :return: What importing them in the head does beyond defining names, in order.
        """
        return self.pair.head.load_order.events_of(
            [part.statement for part in parts], self.head_file
        )

    def referent(
        self, commit: AnalysedCommit, file: PurePosixPath, name: str
    ) -> Referent:
        """
        :param commit: One of the commits.
        :param file: The file in it.
        :param name: A name of the file.
        :return: What it refers to, as the head has it.
        """
        referent = commit.version.referent(file, (name,))
        if commit is self.pair.base:
            return self.pair.successors.followed(referent)
        return self.without_module_path(referent)

    @staticmethod
    def without_module_path(referent: Referent) -> Referent:
        """
        :param referent: What a name refers to.
        :return: The same, a file of the project without its dotted path, as
            :meth:`SuccessorMap.followed` writes it.
        """
        if referent.kind is ReferentKind.MODULE:
            return Referent(referent.kind, referent.file, "", referent.rest)
        return referent

    def means_the_same(self, part: ImportedPart) -> bool:
        """
        :param part: A name both versions import.
        :return: Whether it means the same thing in both.
        """
        before = self.referent(self.pair.base, self.base_file, part.bound_name)
        after = self.referent(self.pair.head, self.head_file, part.bound_name)
        return before == after

    def is_bound_once(
        self, commit: AnalysedCommit, file: PurePosixPath, name: str
    ) -> bool:
        """
        :param commit: One of the commits.
        :param file: The file in it.
        :param name: A name.
        :return: Whether its file binds it once, whatever happens.
        """
        return commit.version.only_binding(file, name) is not None

    def why_it_matters(self, part: ImportedPart) -> str:
        """
        :param part: A name the head imports.
        :return: Why importing it may matter to code that was there, empty when it does
            not.
        """
        name = part.bound_name
        if part.written in {other.written for other in self.base_parts}:
            if name != EVERY_NAME and self.means_the_same(part):
                return ""
            if name == EVERY_NAME:
                return ""
            return "means something else than before"
        if name == EVERY_NAME:
            return "brings every name of a module"
        if part.module_name == FUTURE:
            return "changes how the file is read"
        if not self.is_bound_once(self.pair.head, self.head_file, name):
            return "is bound more than once in the file"
        if self.follows_code(part.unit):
            return "is imported after code that already ran"
        if self.pair.base.version.bindings(self.base_file, name):
            return self.why_respelling_matters(part)
        return self.why_adding_matters(part)

    def why_respelling_matters(self, part: ImportedPart) -> str:
        """
        :param part: A name of the head's imports that the base's file binds too.
        :return: Why it may matter that the import is written another way.
        """
        if not self.means_the_same(part):
            return "means something else than before"
        old = [
            other for other in self.base_parts if other.bound_name == part.bound_name
        ]
        if any(other.is_dotted for other in (*old, part)) and not any(
            other.is_dotted == part.is_dotted for other in old
        ):
            return "was not imported before"
        if self.pair.head.reach.any_reached([part.bound_name]):
            return "is a name code reaches as text"
        old_order, new_order = self.pair.base.load_order, self.pair.head.load_order
        loaded = new_order.modules_run(part.statement, self.head_file)
        if any(new_order.leads_to(each, self.head_file) for each in loaded.files):
            return "leads back to this file"
        ran_before = {
            self.moved_source(event)
            for event in old_order.events_of(
                [other.statement for other in self.base_parts], self.base_file
            )
        }
        runs_now = {event.source for event in self.loads(self.head_parts)}
        lost = {
            self.moved_source(event)
            for event in old_order.events_of(
                [other.statement for other in old[:1]], self.base_file
            )
        } - runs_now
        new = {
            event.source
            for event in new_order.events_of([part.statement], self.head_file)
        } - ran_before
        return (
            "loads something else that does more than define names"
            if (lost or new)
            else ""
        )

    def moved_source(self, event: LoudEvent) -> str:
        """
        :param event: Something that happens on import in the base.
        :return: Where it happens, as the head has it.
        """
        path = PurePosixPath(event.source)
        return self.pair.moved_files.get(path, path).as_posix()

    def follows_code(self, unit: SourceUnit) -> bool:
        """
        :param unit: An import statement of the head.
        :return: Whether anything but imports, comments and documentation comes before.
        """
        return bool(self.code_keys(self.head_units, unit))

    def why_adding_matters(self, part: ImportedPart) -> str:
        """
        :param part: A name of the head's imports the base's file does not bind.
        :return: Why adding it may matter, empty when it does not.
        """
        name = part.bound_name
        base, head = self.pair.base, self.pair.head
        file = self.head_file
        if file.name == PythonFileName.PACKAGE_INITIALIZER:
            return "is now part of what the package gives"
        if part.is_dotted:
            return "loads a module inside a package, which others may see"
        if name in dir(builtins) or name.startswith("__"):
            return "hides a name Python always has"
        if name.startswith(NAMES_READ_BY_PYTEST) or file.name == "conftest.py":
            return "is a name the test runner looks for"
        if name in self.names_used(base, self.base_file):
            return "was used before it was imported"
        if base.version.modules[self.base_file].scopes.top_level.has_wildcard_import:
            return "may have come from an import of every name"
        if file in head.version.files_read_whole or head.reach.reaches_whole_file(file):
            return "is seen by code reading every name of the file"
        if self.is_exported(name):
            return "is listed in __all__"
        referent = head.version.referent(file, (name,))
        if not self.is_certain(part, referent):
            return "could not be followed to a definition"
        if self.is_fixture(referent):
            return "is a fixture tests may ask for by name"
        loaded = head.load_order.modules_run(part.statement, file)
        if any(head.load_order.leads_to(each, file) for each in loaded.files):
            return "leads back to this file"
        without = [other for other in self.head_parts if other.written != part.written]
        if self.loads(without) != self.loads(self.head_parts):
            return "loads something that does more than define names"
        return ""

    def why_removing_matters(self, part: ImportedPart) -> str:
        """
        :param part: A name of the base's imports.
        :return: Why it may matter that the head's lack it, empty when they do not or it
            does not.
        """
        name = part.bound_name
        base, head = self.pair.base, self.pair.head
        if part.written in {other.written for other in self.head_parts}:
            return ""
        if name == EVERY_NAME:
            return "brought every name of a module"
        if part.module_name == FUTURE:
            return "changed how the file is read"
        if head.version.bindings(self.head_file, name):
            return "" if self.means_the_same(part) else "means something else now"
        if part.is_dotted:
            return "loaded a module inside a package, which others may use"
        if name in self.names_used(head, self.head_file):
            return "is still used"
        if (
            FileVariable(self.head_file, name) in head.version.reads_from_other_files
            or self.head_file in head.version.files_read_whole
            or self.base_file in base.version.files_read_whole
        ):
            return "is read from this file by another"
        if base.reach.reaches_whole_file(self.base_file):
            return "was seen by code reading every name of the file"
        if head.reach.any_reached([name]) or head.reach.names_place(
            self.head_file, name
        ):
            return "is a name code reaches as text"
        if self.base_file.name == PythonFileName.PACKAGE_INITIALIZER:
            return "was part of what the package gives"
        referent = base.version.referent(self.base_file, (name,))
        if self.is_fixture(referent, base) or name.startswith(NAMES_READ_BY_PYTEST):
            return "is a name the test runner looks for"
        kept = self.loads(self.head_parts)
        order = base.load_order
        lost = [
            event
            for event in order.events_of([part.statement], self.base_file)
            if event.source not in {other.source for other in kept}
        ]
        return "loaded something that does more than define names" if lost else ""

    def names_used(self, commit: AnalysedCommit, file: PurePosixPath) -> frozenset[str]:
        """
        :param commit: One of the commits.
        :param file: The file in it.
        :return: The names its code looks up in the file.
        """
        places = commit.version.units_of(file).places
        tree = commit.version.modules[file].source.tree
        return frozenset(node.id for node in ModuleNames.found((tree,), places))

    def is_exported(self, name: str) -> bool:
        """
        :param name: A name of the head's file.
        :return: Whether the file lists it for an import of every name.
        """
        units = self.pair.head.version.units_of(self.head_file)
        return any(
            isinstance(node, ast.Constant) and node.value == name
            for unit in units.by_name.get(EXPORTS, ())
            for statement in unit.nodes
            for node in ast.walk(statement)
        )

    def is_certain(self, part: ImportedPart, referent: Referent) -> bool:
        """
        :param part: A name the head imports.
        :param referent: What it refers to.
        :return: Whether that is sure to exist: a definition or file of the project, a
            name the standard library has, or one of a library the base imports.
        """
        if referent.kind in (ReferentKind.DEFINITION, ReferentKind.MODULE):
            return True
        if referent.kind is not ReferentKind.LIBRARY:
            return False
        if part.unit.nodes[0].__class__ is ast.ImportFrom and part.statement.level:
            return False
        package = referent.path.partition(".")[0]
        if package in sys.stdlib_module_names:
            return StandardLibraryName(referent.path).exists
        return referent.path in self.pair.base.version.names_imported

    def is_fixture(
        self, referent: Referent, commit: AnalysedCommit | None = None
    ) -> bool:
        """
        :param referent: What a name refers to.
        :param commit: The commit it is in, the head when ``None``.
        :return: Whether it is a function pytest calls for tests naming it.
        """
        if referent.kind is not ReferentKind.DEFINITION:
            return False
        version = (commit or self.pair.head).version
        units = version.units_of(referent.file).by_name.get(referent.path, ())
        return any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(
                isinstance(part, (ast.Name, ast.Attribute))
                and (part.id if isinstance(part, ast.Name) else part.attr) == "fixture"
                for decorator in node.decorator_list
                for part in ast.walk(decorator)
            )
            for unit in units
            for node in unit.nodes
        )


# %% the standard library


@dataclass(frozen=True)
class StandardLibraryName:
    """
    A dotted path into the standard library of the Python running this.
    """

    path: str
    """
    The path.
    """

    @property
    def exists(self) -> bool:
        """
        Whether it leads to a module, or to a name such a module has.
        """
        if self.path.partition(".")[0] in LOUD_LIBRARIES:
            return False
        module, _, name = self.path.rpartition(".")
        if self.is_module(self.path):
            return True
        return self.is_module(module) and name in dir(importlib.import_module(module))

    @staticmethod
    def is_module(path: str) -> bool:
        """
        :param path: A dotted path whose first part is in the standard library.
        :return: Whether it leads to a module.
        """
        parts = path.split(".")
        for length in range(1, len(parts) + 1):
            found = importlib.util.find_spec(".".join(parts[:length]))
            if found is None:
                return False
            if length < len(parts) and found.submodule_search_locations is None:
                return False
        return bool(path)
