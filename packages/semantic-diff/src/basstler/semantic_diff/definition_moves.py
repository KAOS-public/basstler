"""
Which definitions a change moves to another file, and whether nothing can tell.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import PurePosixPath

from basstler.semantic_diff.commit_pair import AnalysedCommit, CommitPair, FilePair
from basstler.semantic_diff.forms import DefinitionPlace, SuccessorMap
from basstler.semantic_diff.name_places import ModuleNames
from basstler.semantic_diff.project_version import FileVariable, ReferentKind
from basstler.semantic_diff.units import NAMED_KINDS, SourceUnit, UnitKind

OWN_PLACE_NAMES = frozenset(
    {"__name__", "__file__", "__spec__", "__package__", "__doc__", "__path__"}
)
"""
The names that differ from file to file though spelled the same.
"""

OWN_PLACE_ATTRIBUTES = frozenset({"__module__", "__qualname__", "__subclasses__"})
"""
The attributes through which code tells where a class is defined, or in which order.
"""

NAMES_RUN_BY_PYTEST = ("test", "Test", "pytest_")
"""
What the names start with that pytest finds by the file they are in.
"""

# %% moves


@dataclass(frozen=True)
class DefinitionMove:
    """
    One definition at the top level of a file that is in another file of the head.
    """

    base: SourceUnit
    """
    The definition in the base; the heading of a class stands for the whole class.
    """

    head: SourceUnit
    """
    The definition in the head.
    """


@dataclass(frozen=True, eq=False)
class MoveFinder:
    """
    Finds the definitions a change moves.
    """

    pair: CommitPair
    """
    The commits.
    """

    least_likeness: float = 0.6
    """
    The share of lines two definitions of one name must have in common to be one that
    moved.
    """

    def with_successors(self) -> CommitPair:
        """
        :return: The commits, knowing where each moved file and definition is.
        """
        places = {
            DefinitionPlace(move.base.file, move.base.key.name): DefinitionPlace(
                move.head.file, move.head.key.name
            )
            for move in self.moves
        }
        return replace(
            self.pair, successors=SuccessorMap(self.pair.moved_files, places)
        )

    @cached_property
    def moves(self) -> tuple[DefinitionMove, ...]:
        """
        Every moved definition: gone from its file, new in another, the only one of its
        name and kind to be so, and mostly the same.
        """
        gone = self.only_ones(self.lacking_counterpart(is_base=True))
        new = self.only_ones(self.lacking_counterpart(is_base=False))
        return tuple(
            DefinitionMove(unit, new[key])
            for key, unit in gone.items()
            if key in new and self.are_alike(unit, new[key])
        )

    @staticmethod
    def only_ones(
        units: Iterator[SourceUnit],
    ) -> Mapping[tuple[UnitKind, str], SourceUnit]:
        """
        :param units: Definitions.
        :return: Those alone in having their kind and name, by both.
        """
        found = list(units)
        counts = Counter((unit.key.kind, unit.key.name) for unit in found)
        return {
            (unit.key.kind, unit.key.name): unit
            for unit in found
            if counts[unit.key.kind, unit.key.name] == 1
        }

    def lacking_counterpart(self, is_base: bool) -> Iterator[SourceUnit]:
        """
        :param is_base: Whether to look in the base.
        :return: Its top level definitions, in the files the change touches, whose file
            in the other commit defines no such name.
        """
        for files in self.pair.file_pairs:
            own, other = self.sides(files, is_base)
            if own[1] is None:
                continue
            known = (
                other[0].version.units_of(other[1]).by_name
                if other[1] is not None
                else {}
            )
            for unit in own[0].version.units_of(own[1]).members_of(""):
                if unit.key.kind in NAMED_KINDS and unit.key.name not in known:
                    yield unit

    def sides(
        self, files: FilePair, is_base: bool
    ) -> tuple[
        tuple[AnalysedCommit, PurePosixPath | None],
        tuple[AnalysedCommit, PurePosixPath | None],
    ]:
        """
        :param files: A file in both commits.
        :param is_base: Which comes first.
        :return: Each commit with the file's path in it.
        """
        base, head = (self.pair.base, files.base), (self.pair.head, files.head)
        return (base, head) if is_base else (head, base)

    def are_alike(self, base: SourceUnit, head: SourceUnit) -> bool:
        """
        :param base: A definition of the base.
        :param head: One of the head.
        :return: Whether they have most of their lines in common.
        """
        before = self.lines_of(self.pair.base, base)
        after = self.lines_of(self.pair.head, head)
        matcher = SequenceMatcher(None, before, after, autojunk=False)
        return matcher.ratio() >= self.least_likeness

    @staticmethod
    def lines_of(commit: AnalysedCommit, unit: SourceUnit) -> list[str]:
        """
        :param commit: A commit.
        :param unit: A definition of it.
        :return: The text of its lines, a class's members included.
        """
        return [
            line.strip()
            for inner in commit.version.units_of(unit.file).within(unit)
            for line in inner.stripped_lines
        ]


# %% whether a move can be told


@dataclass(frozen=True, eq=False)
class MoveConditions:
    """
    Checks that moving one definition changes nothing for any code.
    """

    pair: CommitPair
    """
    The commits, knowing every move.
    """

    move: DefinitionMove
    """
    The move.
    """

    @property
    def name(self) -> str:
        """
        The name of what moved.
        """
        return self.move.base.key.name

    def why_not_proven(self) -> str:
        """
        :return: The first condition that does not hold, empty when all do.
        """
        checks = (
            self.why_name_matters,
            self.why_places_matter,
            self.why_reading_place_matters,
            self.why_running_matters,
        )
        return next((reason for check in checks if (reason := check())), "")

    def why_name_matters(self) -> str:
        """
        :return: How code finds the definition by its name or file, empty when it does
            not.
        """
        base, head = self.pair.base, self.pair.head
        before, after = self.move.base.file, self.move.head.file
        name = self.name
        if name.startswith(NAMES_RUN_BY_PYTEST) or name.startswith("__"):
            return "its name is one Python or the test runner looks for"
        if "conftest.py" in (before.name, after.name):
            return "tests find what conftest.py holds by where it is"
        for commit, file in ((base, before), (head, after)):
            if commit.reach.reaches_whole_file(file) or (
                file in commit.version.files_read_whole
            ):
                return f"code reads every name of {file.name}"
        texts = {*self.names_read(base, before), name}
        reached = base.reach.any_reached([name]) or head.reach.any_reached(texts)
        if reached:
            return f"code reaches {reached} as text"
        for commit, file in ((base, before), (head, after), (head, before)):
            if file in commit.version.modules and commit.reach.names_place(file, name):
                return "a text names its place"
        return ""

    def names_read(self, commit: AnalysedCommit, file: PurePosixPath) -> set[str]:
        """
        :param commit: The base or the head.
        :param file: The definition's file in it.
        :return: The names of its file the definition looks up.
        """
        unit = self.move.base if commit is self.pair.base else self.move.head
        places = commit.version.units_of(file).places
        return {node.id for node in ModuleNames.found(tuple(unit.nodes), places)}

    def why_places_matter(self) -> str:
        """
        :return: What the name also is in either file, empty when it is only this
            definition.
        """
        base, head = self.pair.base.version, self.pair.head.version
        before, after = self.move.base.file, self.move.head.file
        if base.only_binding(before, self.name) is None:
            return "its old file gives the name more than once"
        if head.only_binding(after, self.name) is None:
            return "its new file gives the name more than once"
        arrived_from = {
            old for old, new in self.pair.moved_files.items() if new == after
        } or {after}
        for file in arrived_from & set(base.modules):
            if base.bindings(file, self.name) and base.referent(
                file, (self.name,)
            ) != base.referent(before, (self.name,)):
                return "its new file gave the name to something else"
        old_file = self.pair.moved_files.get(before, before)
        if old_file not in head.modules:
            return self.why_left_behind(old_file)
        if head.bindings(old_file, self.name):
            here = head.referent(old_file, (self.name,))
            if here != head.referent(after, (self.name,)):
                return "its old file gives the name to something else"
            return ""
        return self.why_left_behind(old_file)

    def why_left_behind(self, old_file: PurePosixPath) -> str:
        """
        :param old_file: The old file, without the name.
        :return: Who still reads the name there, empty when nobody does.
        """
        head = self.pair.head.version
        if FileVariable(old_file, self.name) in head.reads_from_other_files:
            return "another file still reads it from its old file"
        if old_file in head.modules and self.name in {
            node.id
            for node in ModuleNames.found(
                (head.modules[old_file].source.tree,), head.units_of(old_file).places
            )
        }:
            return "its old file still uses it"
        return ""

    def why_reading_place_matters(self) -> str:
        """
        :return: What in the definition depends on its file, empty when nothing does.
        """
        base, head = self.pair.base, self.pair.head
        for commit, unit in ((base, self.move.base), (head, self.move.head)):
            own = self.names_read(commit, unit.file) & OWN_PLACE_NAMES
            if own:
                return f"it reads {min(own)}"
            variables = [
                name
                for name in sorted(self.names_read(commit, unit.file))
                if commit.version.referent(unit.file, (name,)).kind
                is ReferentKind.VARIABLE
            ]
            if variables:
                return f"what {variables[0]} is cannot be told"
            for node in unit.nodes:
                for part in ast.walk(node):
                    if isinstance(part, ast.Global):
                        return "it assigns a name of its file"
                    if (
                        isinstance(part, ast.Attribute)
                        and part.attr in OWN_PLACE_ATTRIBUTES
                    ):
                        return f"it reads {part.attr}"
        sources = [
            commit.version.modules[unit.file].source
            for commit, unit in ((base, self.move.base), (head, self.move.head))
        ]
        if sources[0].keeps_annotations_as_text != sources[1].keeps_annotations_as_text:
            return "one file keeps annotations as text and the other does not"
        return self.why_class_place_matters()

    def why_class_place_matters(self) -> str:
        """
        :return: What could read the module of a moved class, empty when nothing does.
        """
        if self.move.base.key.kind is not UnitKind.CLASS:
            return ""
        effects = self.pair.head.effects
        for ancestor in effects.ancestors(self.move.head):
            if ancestor.kind is not ReferentKind.DEFINITION:
                continue
            definition = effects.definition(ancestor)
            if definition is None or any(
                isinstance(part, ast.Attribute) and part.attr in OWN_PLACE_ATTRIBUTES
                for part in ast.walk(definition)
            ):
                return f"{ancestor.path}, which it derives from, may tell its file"
        return ""

    def why_running_matters(self) -> str:
        """
        :return: What defining it does beyond giving it a name, empty for nothing.
        """
        if not self.pair.base.effects.is_quiet(self.move.base):
            return "defining it does more than give it a name"
        if not self.pair.head.effects.is_quiet(self.move.head):
            return "defining it does more than give it a name"
        return ""
