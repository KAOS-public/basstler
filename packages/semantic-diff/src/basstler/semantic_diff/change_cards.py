"""
The changed units of a comparison gathered into cards, and which card uses which.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property

from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.comparison import CommitComparison
from basstler.semantic_diff.forms import DefinitionPlace, FormReader
from basstler.semantic_diff.project_version import ProjectVersion, ReferentKind
from basstler.semantic_diff.units import SourceUnit, UnitKind
from basstler.semantic_diff.verdicts import UnitComparison

TEST_NAMES = ("test", "Test")
"""
What the names start with that pytest runs.
"""

# %% one card


@dataclass(frozen=True)
class ChangeCard:
    """
    What is left to read of one definition at the top level of a file, or of what is
    loose in the file.
    """

    place: DefinitionPlace
    """
    The file and the definition's name, empty for what is loose.
    """

    units: tuple[UnitComparison, ...]
    """
    Its units left to read.
    """

    @property
    def part(self) -> CodePart:
        """
        Whether it ships or tests.
        """
        return CodePart.of_file(self.place.file)

    @property
    def is_loose(self) -> bool:
        """
        Whether it is what no definition of the file holds.
        """
        return not self.place.name

    @property
    def is_test(self) -> bool:
        """
        Whether pytest runs it.
        """
        return self.part is CodePart.TESTS and self.place.name.startswith(TEST_NAMES)

    @property
    def order(self) -> tuple[str, int]:
        """
        What sorts cards by file and line.
        """
        first = min(unit.present.lines.first for unit in self.units)
        return (self.place.file.as_posix(), first)

    @property
    def changes_what_callers_see(self) -> bool:
        """
        Whether something public in it is new, gone, or opened differently: its name,
        its parameters, what a class derives from, or a value.
        """
        return any(self.is_seen_by_callers(unit) for unit in self.units)

    @staticmethod
    def is_seen_by_callers(unit: UnitComparison) -> bool:
        """
        :param unit: A unit left to read.
        :return: Whether what changed in it is seen from outside.
        """
        present = unit.present
        if any(part.startswith("_") for part in present.key.name.split(".")):
            return False
        if unit.base is None or unit.head is None:
            return present.defines_name
        if present.key.kind not in (UnitKind.FUNCTION, UnitKind.METHOD):
            return present.defines_name
        return any(
            not left.isdisjoint(
                range(
                    source.first_code_line,
                    max(source.nodes[0].body[0].lineno, source.first_code_line + 1),
                )
            )
            for source, left in (
                (unit.base, unit.left.base),
                (unit.head, unit.left.head),
            )
        )


# %% the cards of a comparison


@dataclass(frozen=True, eq=False)
class ChangeCards:
    """
    The cards of a comparison and how they hang together.
    """

    comparison: CommitComparison
    """
    The comparison.
    """

    @staticmethod
    def top_name(unit: SourceUnit) -> str:
        """
        :param unit: A unit.
        :return: The name of the definition at the top level of the file that it is or
            is in, empty for what is loose there.
        """
        if unit.is_top_level and not unit.defines_name:
            return ""
        return unit.key.name.partition(".")[0]

    @cached_property
    def by_place(self) -> Mapping[DefinitionPlace, ChangeCard]:
        """
        Each card by its place, in the order of files and lines.
        """
        units: dict[DefinitionPlace, list[UnitComparison]] = defaultdict(list)
        for file in self.comparison.files:
            for unit in file.units:
                if not unit.verdict.is_proven:
                    place = DefinitionPlace(file.path, self.top_name(unit.present))
                    units[place].append(unit)
        cards = [ChangeCard(place, tuple(found)) for place, found in units.items()]
        return {card.place: card for card in sorted(cards, key=lambda card: card.order)}

    @cached_property
    def places_by_source(self) -> tuple[Mapping[DefinitionPlace, DefinitionPlace], ...]:
        """
        The card's place of each definition, by its place in the base and in the head.
        """
        base: dict[DefinitionPlace, DefinitionPlace] = {}
        head: dict[DefinitionPlace, DefinitionPlace] = {}
        for card in self.by_place.values():
            for unit in card.units:
                for source, places in ((unit.base, base), (unit.head, head)):
                    if source is not None and not card.is_loose:
                        name = self.top_name(source)
                        places[DefinitionPlace(source.file, name)] = card.place
        return (base, head)

    @cached_property
    def uses(self) -> Mapping[DefinitionPlace, tuple[DefinitionPlace, ...]]:
        """
        The other cards each card uses, by the place of the user.
        """
        pair = self.comparison.pair
        found: dict[DefinitionPlace, dict[DefinitionPlace, None]] = {}
        for card in self.by_place.values():
            used: dict[DefinitionPlace, None] = {}
            for unit in card.units:
                for version, source, places in (
                    (pair.base.version, unit.base, self.places_by_source[0]),
                    (pair.head.version, unit.head, self.places_by_source[1]),
                ):
                    for place in self.definitions_named(version, source):
                        if place in places and places[place] != card.place:
                            used.setdefault(places[place])
            found[card.place] = used
        return {user: tuple(used) for user, used in found.items()}

    @staticmethod
    def definitions_named(
        version: ProjectVersion, unit: SourceUnit | None
    ) -> Iterator[DefinitionPlace]:
        """
        :param version: One of the commits.
        :param unit: A unit of it, if any.
        :return: The place of every definition of the project it names; those the
            members of a class name aside.
        """
        if unit is None:
            return
        forms = FormReader(version, unit.file)
        parts: list[ast.AST] = list(unit.nodes)
        if unit.key.kind is UnitKind.CLASS:
            heading = unit.nodes[0]
            parts = [*heading.decorator_list, *heading.bases, *heading.keywords]
        for part in parts:
            for node in ast.walk(part):
                if not isinstance(node, (ast.Name, ast.Attribute)):
                    continue
                referent = forms.referent(node)
                if referent is not None and referent.kind is ReferentKind.DEFINITION:
                    yield DefinitionPlace(
                        referent.file, referent.path.partition(".")[0]
                    )
