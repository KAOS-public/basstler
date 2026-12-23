"""
Whether definitions put in another order within their file still do the same.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from basstler.code_catalogue.python_source import ParsedSource
from basstler.semantic_diff.commit_pair import AnalysedCommit
from basstler.semantic_diff.name_places import DefinitionNode
from basstler.semantic_diff.unit_matching import UnitMatch
from basstler.semantic_diff.units import FileUnits, SourceUnit, UnitKind

ORDERED_BY_TEST_RUNNER = ("test", "Test")
"""
What the names start with that pytest runs in the order they are written.
"""

LARGE_WEIGHT = 1_000_000
"""
What a unit whose place always matters counts, against its lines for any other.
"""

# %% names used while a file loads


@dataclass(frozen=True, eq=False)
class LoadTimeNames:
    """
    The names each unit of one file may read while the file loads.
    """

    units: FileUnits
    """
    The file.
    """

    names_by_line: dict[int, frozenset[str]] = field(default_factory=dict)
    """
    :meth:`names_read` of each unit asked for so far, by its first line.
    """

    def names_read(self, unit: SourceUnit) -> frozenset[str]:
        """
        :param unit: A unit of the file.
        :return: Every name reading it may look up, those in any function of the file
            it reaches included.
        """
        if unit.lines.first not in self.names_by_line:
            self.names_by_line[unit.lines.first] = self.closed(self.own_names(unit))
        return self.names_by_line[unit.lines.first]

    def own_names(self, unit: SourceUnit) -> set[str]:
        """
        :param unit: A unit of the file.
        :return: The names it reads itself: all in its statements but those in the body
            of a function it only defines.
        """
        found: set[str] = set()
        for node in unit.nodes:
            found |= self.names_running(node)
        return found

    def names_running(self, node: ast.AST) -> set[str]:
        """
        :param node: A part of the source that runs.
        :return: The names read while it does.
        """
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            outside = [*node.decorator_list, node.args]
            if node.returns is not None:
                outside.append(node.returns)
            return {
                name.id
                for part in outside
                for name in ast.walk(part)
                if isinstance(name, ast.Name)
            }
        found = {node.id} if isinstance(node, ast.Name) else set()
        for child in ast.iter_child_nodes(node):
            found |= self.names_running(child)
        return found

    def closed(self, names: set[str]) -> frozenset[str]:
        """
        :param names: Names read.
        :return: Those, and every name in the definitions of the file they lead to.
        """
        pending, seen = set(names), set(names)
        while pending:
            for unit in self.units.by_name.get(pending.pop(), ()):
                inner = {
                    name.id
                    for node in unit.nodes
                    for name in ast.walk(node)
                    if isinstance(name, ast.Name)
                }
                pending |= inner - seen
                seen |= inner
        return frozenset(seen)


# %% the order within one file or class


@dataclass(frozen=True, eq=False)
class UnitOrder:
    """
    The order of the units two versions of a file or class share.
    """

    commit: AnalysedCommit
    """
    The head.
    """

    base_commit: AnalysedCommit
    """
    The base.
    """

    matches: tuple[UnitMatch, ...]
    """
    The units directly in it, those of one version only and comments included.
    """

    def moved(self) -> dict[int, str]:
        """
        :return: Each unit out of its place, by its first line in the head, with what
            its place may matter for, empty when it does not matter.
        """
        shared = [
            match
            for match in self.matches
            if match.base and match.head and match.head.key.kind is not UnitKind.COMMENT
        ]
        shared.sort(key=lambda match: match.head.lines.first)
        kept = self.heaviest_in_order(shared)
        return {
            match.head.lines.first: self.why_it_matters(match, shared)
            for number, match in enumerate(shared)
            if number not in kept
        }

    def heaviest_in_order(self, shared: Sequence[UnitMatch]) -> set[int]:
        """
        :param shared: The units both versions have, in the head's order.
        :return: The numbers of those counted as staying: in one order in both, and as
            many lines as possible, those whose place always matters first.
        """
        best: list[tuple[int, int | None]] = []
        for number, match in enumerate(shared):
            previous = max(
                (
                    (best[other][0], other)
                    for other in range(number)
                    if shared[other].base.lines.first < match.base.lines.first
                ),
                default=(0, None),
            )
            best.append((previous[0] + self.weight(match), previous[1]))
        kept: set[int] = set()
        current = max(range(len(best)), key=lambda n: best[n][0], default=None)
        while current is not None:
            kept.add(current)
            current = best[current][1]
        return kept

    def weight(self, match: UnitMatch) -> int:
        """
        :param match: A unit both versions have.
        :return: How much it counts as staying in place.
        """
        lines = len(match.head.stripped_lines)
        return lines + (LARGE_WEIGHT if self.is_fixed(match.head) else 0)

    @staticmethod
    def is_fixed(unit: SourceUnit) -> bool:
        """
        :param unit: A unit.
        :return: Whether its place always matters: a loose statement, a value of a
            class, or what the test runner runs in order.
        """
        return (
            unit.key.kind in (UnitKind.STATEMENT, UnitKind.DESCRIPTION)
            or (unit.key.kind is UnitKind.VALUE and not unit.is_top_level)
            or unit.simple_name.startswith(ORDERED_BY_TEST_RUNNER)
        )

    def why_it_matters(self, match: UnitMatch, shared: Iterable[UnitMatch]) -> str:
        """
        :param match: A unit out of its place.
        :param shared: The units both versions have.
        :return: What its place may matter for, empty when it does not.
        """
        unit = match.head
        if self.is_fixed(unit):
            return "its order always counts"
        if self.commit.reach.reaches_whole_file(unit.file):
            return "code reads the file's names from a table"
        if not self.is_plain(unit):
            return "defining it does more than give it a name"
        if not unit.is_top_level and self.is_listed(unit):
            return "code may list what its class holds"
        for other in shared:
            if other is match or not self.crossed(match, other):
                continue
            for commit, first, second in (
                (self.commit, unit, other.head),
                (self.base_commit, match.base, other.base),
            ):
                names = LoadTimeNames(commit.version.units_of(first.file))
                if other.head.simple_name in names.names_read(
                    first
                ) or unit.simple_name in names.names_read(second):
                    return f"{other.head.simple_name or 'a statement'} is tied to it"
        return ""

    def is_listed(self, unit: SourceUnit) -> bool:
        """
        :param unit: A unit of a class.
        :return: Whether what the class holds may be read in order.
        """
        units = self.commit.version.units_of(unit.file)
        return self.commit.reach.lists_classes or not all(
            self.commit.effects.is_quiet(owner)
            for owner in units.by_name.get(unit.owner, ())
        )

    def is_plain(self, unit: SourceUnit) -> bool:
        """
        :param unit: A unit of the head.
        :return: Whether running it only binds its name, once in its file or class, and
            it is no fixture of a test.
        """
        if not self.commit.effects.is_quiet(unit):
            return False
        units = self.commit.version.units_of(unit.file)
        if len(units.by_name.get(unit.key.name, ())) != 1:
            return False
        decorators = [
            decorator
            for node in unit.nodes
            if isinstance(node, DefinitionNode)
            for decorator in node.decorator_list
        ]
        return not any(
            (ParsedSource.dotted_path(self.called(decorator)) or ("",))[-1] == "fixture"
            for decorator in decorators
        )

    @staticmethod
    def called(decorator: ast.expr) -> ast.expr:
        """
        :param decorator: A decorator.
        :return: What it names, without what it is given.
        """
        return decorator.func if isinstance(decorator, ast.Call) else decorator

    @staticmethod
    def crossed(match: UnitMatch, other: UnitMatch) -> bool:
        """
        :param match: A unit both versions have.
        :param other: Another.
        :return: Whether they swapped sides.
        """
        return (match.base.lines.first < other.base.lines.first) != (
            match.head.lines.first < other.head.lines.first
        )
