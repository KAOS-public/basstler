"""
The order cards are read in: what a caller sees first, helpers under what uses them,
tests beside what they test.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum
from functools import cached_property

from basstler.semantic_diff.change_cards import ChangeCard, ChangeCards
from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.forms import DefinitionPlace

# %% sections


@dataclass(frozen=True)
class SectionText:
    """
    What a section is called and how to read it.
    """

    title: str
    """
    Its title.
    """

    explanation: str
    """
    How to read it.
    """


class ReadingSection(Enum):
    """
    The sections of the document, in order.
    """

    CALLERS = SectionText(
        "New or changed for whoever uses it",
        "Something public is new, gone or takes other parameters. Under each stands "
        "the changed code it uses, and the tests beside what they test.",
    )
    """
    Chains that start with a change others see.
    """

    INSIDE = SectionText(
        "Changed inside, used as before",
        "The name and the parameters are what they were; the code in it is not.",
    )
    """
    Chains that start with a change others do not see.
    """

    LOOSE = SectionText(
        "Imports and other loose lines",
        "What stands outside every function, class and value and may matter.",
    )
    """
    What no definition holds.
    """

    TESTS = SectionText(
        "Tests of code that did not change",
        "These tests name nothing shown above.",
    )
    """
    Tests without a changed subject.
    """


# %% one card in its place


@dataclass(frozen=True)
class PlacedCard:
    """
    A card where it is read.
    """

    card: ChangeCard
    """
    The card.
    """

    section: ReadingSection
    """
    The section it is in.
    """

    depth: int = 0
    """
    How far below the first card of its chain it stands.
    """

    connection: str = ""
    """
    Why it stands there, empty for the first card of a chain.
    """


@dataclass
class ReadingOrder:
    """
    Puts the cards of a comparison in order.
    """

    cards: ChangeCards
    """
    The cards.
    """

    placed: dict[DefinitionPlace, PlacedCard] = field(default_factory=dict)
    """
    The cards placed so far, in order.
    """

    def in_order(self) -> tuple[PlacedCard, ...]:
        """
        :return: Every card once, section by section.
        """
        self.placed = {}
        for section, roots in (
            (ReadingSection.CALLERS, self.roots(is_seen=True)),
            (ReadingSection.INSIDE, self.roots(is_seen=False)),
        ):
            for card in roots:
                self.place(PlacedCard(card, section))
        for card in self.definitions(CodePart.SOURCE):
            section = (
                ReadingSection.CALLERS
                if card.changes_what_callers_see
                else ReadingSection.INSIDE
            )
            self.place(PlacedCard(card, section))
        for card in self.cards.by_place.values():
            if card.is_loose:
                self.place(PlacedCard(card, ReadingSection.LOOSE))
        tests = self.definitions(CodePart.TESTS)
        for card in sorted(tests, key=lambda card: not card.is_test):
            self.place(PlacedCard(card, ReadingSection.TESTS))
        numbers = {section: number for number, section in enumerate(ReadingSection)}
        return tuple(
            sorted(self.placed.values(), key=lambda placed: numbers[placed.section])
        )

    def definitions(self, part: CodePart) -> list[ChangeCard]:
        """
        :param part: Whether to give what ships or what tests.
        :return: The cards of definitions in it, by file and line.
        """
        return [
            card
            for card in self.cards.by_place.values()
            if card.part is part and not card.is_loose
        ]

    def roots(self, is_seen: bool) -> Iterator[ChangeCard]:
        """
        :param is_seen: Whether callers see what changed in them.
        :return: The definitions that ship and that no other changed one uses.
        """
        source = self.definitions(CodePart.SOURCE)
        used = {place for card in source for place in self.cards.uses[card.place]}
        for card in source:
            if card.place not in used and card.changes_what_callers_see is is_seen:
                yield card

    def place(self, placed: PlacedCard) -> None:
        """
        Place a card unless it is, then its tests and the changed code it uses.

        :param placed: The card in its place.
        """
        place = placed.card.place
        if place in self.placed:
            return
        self.placed[place] = placed
        name = place.name
        if placed.card.part is CodePart.TESTS:
            used = self.used_cards(placed.card, CodePart.TESTS)
            self.place_under(placed, used, f"helps {name}")
            return
        tests = self.tests_by_subject.get(place, ())
        self.place_under(placed, tests, f"tests {name}")
        used = self.used_cards(placed.card, CodePart.SOURCE)
        self.place_under(placed, used, f"used by {name}")

    def place_under(
        self, above: PlacedCard, cards: Iterable[ChangeCard], connection: str
    ) -> None:
        """
        :param above: A card in its place.
        :param cards: Those that belong under it.
        :param connection: How they belong to it.
        """
        for card in cards:
            if not card.is_loose and not above.card.is_loose:
                self.place(PlacedCard(card, above.section, above.depth + 1, connection))

    def used_cards(self, card: ChangeCard, part: CodePart) -> list[ChangeCard]:
        """
        :param card: A card.
        :param part: Whether to give what ships or what tests.
        :return: The cards of that part it uses, by file and line.
        """
        used = [
            self.cards.by_place[place]
            for place in self.cards.uses[card.place]
            if self.cards.by_place[place].part is part
        ]
        return sorted(used, key=lambda other: other.order)

    # what each test tests

    @cached_property
    def tests_by_subject(self) -> Mapping[DefinitionPlace, tuple[ChangeCard, ...]]:
        """
        The tests of each changed definition that ships.
        """
        found: dict[DefinitionPlace, list[ChangeCard]] = defaultdict(list)
        for card in self.definitions(CodePart.TESTS):
            if card.is_test and (subject := self.subject(card)) is not None:
                found[subject].append(card)
        return {place: tuple(cards) for place, cards in found.items()}

    def subject(self, test: ChangeCard) -> DefinitionPlace | None:
        """
        :param test: A test.
        :return: The changed definition it tests: of those it names itself, or else its
            changed helpers name, one in the file its own file is named after, or else
            the first; ``None`` when it names none.
        """
        pending, seen = [test], {test.place}
        while pending:
            named = [
                used
                for card in pending
                for used in self.used_cards(card, CodePart.SOURCE)
                if not used.is_loose
            ]
            if named:
                own_file = [
                    card
                    for card in named
                    if test.place.file.stem == f"test_{card.place.file.stem}"
                ]
                return (own_file or named)[0].place
            helpers = {
                card.place: card
                for used in pending
                for card in self.used_cards(used, CodePart.TESTS)
                if card.place not in seen
            }
            seen |= set(helpers)
            pending = list(helpers.values())
        return None
