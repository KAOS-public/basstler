"""
Which function or class of one version is which of another, also when it was renamed or
moved.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from functools import cached_property

from semantic_diff.code_base import CodeBase, DefinitionPlace
from semantic_diff.definitions import Definition


class MatchGround(StrEnum):
    """
    Why two definitions are taken for one.
    """

    SAME_PLACE = "same file and name"
    """
    Both have the same file and address, or their owners are matched and they have the
    same name in them.
    """

    SAME_CODE = "same code"
    """
    Their code is the same but for the name, and no other definition left has that code.
    """

    SIMILAR_CODE = "similar code"
    """
    Their code is alike enough, and no other pair comes near.
    """


@dataclass(frozen=True)
class DefinitionPair:
    """
    A definition of the version before and the one of the version after it is taken for.
    """

    before: DefinitionPlace
    """
    Where it was.
    """

    after: DefinitionPlace
    """
    Where it is.
    """

    ground: MatchGround
    """
    Why the two are taken for one.
    """

    similarity: float = 1.0
    """
    The share of words and signs both have in common, in the same order.
    """


@dataclass(frozen=True)
class SimilarityLevels:
    """
    How alike two definitions must be to be taken for one.
    """

    same_name: float = 0.6
    """
    Enough for two of the same name in different places.
    """

    other_name: float = 0.8
    """
    Enough for two of different names.
    """

    possible: float = 0.5
    """
    Enough to be listed as a possible match.
    """

    margin: float = 0.1
    """
    How far the second best candidate of either must stay behind.
    """

    smallest: int = 12
    """
    The fewest words and signs a definition must have to be known by its code.
    """


@dataclass(frozen=True)
class DefinitionMatcher:
    """
    Matches the definitions of two versions of the code.

    Definitions with the same place are matched first and whatever else is left by its
    code, so that a function part of which was extracted is not taken for the extracted
    one.
    """

    before: CodeBase
    """
    The version before.
    """

    after: CodeBase
    """
    The version after.
    """

    levels: SimilarityLevels = SimilarityLevels()
    """
    How alike two definitions must be.
    """

    # %%% what there is to match

    @staticmethod
    def places(code: CodeBase) -> dict[DefinitionPlace, Definition]:
        """
        :param code: A version of the code.
        :return: Its definitions by their place, those holding others first.
        """
        return {
            DefinitionPlace(path, address): definition
            for path in sorted(code.files)
            if (table := code.definitions(path)) is not None
            for address, definition in table.by_address.items()
        }

    @cached_property
    def before_places(self) -> dict[DefinitionPlace, Definition]:
        """
        The definitions of the version before.
        """
        return self.places(self.before)

    @cached_property
    def after_places(self) -> dict[DefinitionPlace, Definition]:
        """
        The definitions of the version after.
        """
        return self.places(self.after)

    @cached_property
    def tokens(self) -> dict[tuple[bool, DefinitionPlace], list[str]]:
        """
        The code of each definition compared so far, by whether it is of the version
        after and by its place.
        """
        return {}

    def tokens_of(self, place: DefinitionPlace, is_after: bool) -> list[str]:
        """
        :param place: A definition.
        :param is_after: Whether it is one of the version after.
        :return: The words and signs of its code.
        """
        key = (is_after, place)
        if key not in self.tokens:
            code = self.after if is_after else self.before
            self.tokens[key] = code.definitions(place.file).body_tokens(
                code.definition(place)
            )
        return self.tokens[key]

    # %%% matching

    @cached_property
    def pairs(self) -> tuple[DefinitionPair, ...]:
        """
        The definitions that are certainly the same, those holding others first.
        """
        return self.matched[0]

    @cached_property
    def possible_pairs(self) -> tuple[DefinitionPair, ...]:
        """
        Further definitions that may be the same.
        """
        return self.matched[1]

    @cached_property
    def after_by_before(self) -> dict[DefinitionPlace, DefinitionPlace]:
        """
        Where each certainly matched definition is in the version after.
        """
        return {pair.before: pair.after for pair in self.pairs}

    @cached_property
    def matched(self) -> tuple[tuple[DefinitionPair, ...], tuple[DefinitionPair, ...]]:
        """
        :attr:`pairs` and :attr:`possible_pairs`.
        """
        certain: list[DefinitionPair] = []
        possible: list[DefinitionPair] = []
        self.match_by_place(certain)
        while True:
            left_before, left_after = self.unmatched(certain)
            found = [*self.same_code(left_before, left_after)]
            if not found:
                found, possible = self.similar_code(left_before, left_after)
            if not found:
                break
            certain += found
            self.match_by_place(certain)
        return tuple(certain), tuple(possible)

    def match_by_place(self, certain: list[DefinitionPair]) -> None:
        """
        Add the pairs that have the same name in the same place, or in a matched owner.

        :param certain: The pairs found so far.
        """
        owners = {pair.before: pair.after for pair in certain}
        taken = set(owners.values())
        for place, definition in self.before_places.items():
            if place in owners:
                continue
            owner = DefinitionPlace(place.file, definition.owner_address)
            new_owner = owners.get(owner, owner)
            last = place.address.removeprefix(f"{owner.address}.")
            address = f"{new_owner.address}.{last}" if new_owner.address else last
            candidate = DefinitionPlace(new_owner.file, address)
            other = self.after_places.get(candidate)
            if (
                other is None
                or candidate in taken
                or other.is_function != definition.is_function
                or (owner.address and owner not in owners)
            ):
                continue
            owners[place] = candidate
            taken.add(candidate)
            certain.append(DefinitionPair(place, candidate, MatchGround.SAME_PLACE))

    def unmatched(
        self, certain: list[DefinitionPair]
    ) -> tuple[list[DefinitionPlace], list[DefinitionPlace]]:
        """
        :param certain: The pairs found so far.
        :return: The definitions of each version in none of them.
        """
        before = {pair.before for pair in certain}
        after = {pair.after for pair in certain}
        return (
            [place for place in self.before_places if place not in before],
            [place for place in self.after_places if place not in after],
        )

    def same_code(
        self, before: list[DefinitionPlace], after: list[DefinitionPlace]
    ) -> Iterator[DefinitionPair]:
        """
        :param before: Unmatched definitions of the version before.
        :param after: Unmatched definitions of the version after.
        :return: The pairs with the same code that no other one has; of several with the
            same code and name, none.
        """
        by_code: tuple[dict[tuple, list[DefinitionPlace]], ...] = ({}, {})
        for is_after, places in enumerate((before, after)):
            for place in places:
                table = self.after_places if is_after else self.before_places
                tokens = self.tokens_of(place, bool(is_after))
                if len(tokens) < self.levels.smallest:
                    continue
                key = (table[place].is_function, *tokens)
                by_code[is_after].setdefault(key, []).append(place)
        for key, places in by_code[0].items():
            others = by_code[1].get(key, [])
            for place in places:
                name = self.before_places[place].name
                same_name = [
                    one for one in others if self.after_places[one].name == name
                ]
                rivals = [
                    one for one in places if self.before_places[one].name == name
                ]
                if len(same_name) == 1 and len(rivals) == 1:
                    yield DefinitionPair(place, same_name[0], MatchGround.SAME_CODE)
                elif len(places) == 1 and len(others) == 1:
                    yield DefinitionPair(place, others[0], MatchGround.SAME_CODE)

    def similar_code(
        self, before: list[DefinitionPlace], after: list[DefinitionPlace]
    ) -> tuple[list[DefinitionPair], list[DefinitionPair]]:
        """
        :param before: Unmatched definitions of the version before.
        :param after: Unmatched definitions of the version after.
        :return: The pairs that are certainly the same, and those that may be.
        """
        candidates = sorted(
            (
                DefinitionPair(place, other, MatchGround.SIMILAR_CODE, similarity)
                for place in before
                for other in after
                if (similarity := self.similarity(place, other)) >= self.levels.possible
            ),
            key=lambda pair: (
                -pair.similarity,
                str(pair.before),
                str(pair.after),
            ),
        )
        by_before: dict[DefinitionPlace, list[DefinitionPair]] = {}
        by_after: dict[DefinitionPlace, list[DefinitionPair]] = {}
        for pair in candidates:
            by_before.setdefault(pair.before, []).append(pair)
            by_after.setdefault(pair.after, []).append(pair)
        certain: list[DefinitionPair] = []
        possible: list[DefinitionPair] = []
        taken: set[tuple[bool, DefinitionPlace]] = set()
        for pair in candidates:
            if {(False, pair.before), (True, pair.after)} & taken:
                continue
            taken |= {(False, pair.before), (True, pair.after)}
            rival = max(
                (
                    one.similarity
                    for one in (*by_before[pair.before], *by_after[pair.after])
                    if one is not pair
                ),
                default=0.0,
            )
            is_certain = (
                pair.similarity >= self.level_for(pair)
                and pair.similarity - rival >= self.levels.margin
            )
            (certain if is_certain else possible).append(pair)
        return certain, possible

    def level_for(self, pair: DefinitionPair) -> float:
        """
        :param pair: Two definitions.
        :return: How alike they must be to be certainly the same.
        """
        has_same_name = (
            self.before_places[pair.before].name == self.after_places[pair.after].name
        )
        return self.levels.same_name if has_same_name else self.levels.other_name

    def similarity(self, before: DefinitionPlace, after: DefinitionPlace) -> float:
        """
        :param before: A definition of the version before.
        :param after: A definition of the version after.
        :return: The share of words and signs they have in common in the same order,
            zero when they cannot be the same or come nowhere near the lowest level.
        """
        if (before, after) not in self.similarities:
            self.similarities[before, after] = self.computed_similarity(before, after)
        return self.similarities[before, after]

    @cached_property
    def similarities(self) -> dict[tuple[DefinitionPlace, DefinitionPlace], float]:
        """
        The similarity of each two definitions compared so far.
        """
        return {}

    def computed_similarity(
        self, before: DefinitionPlace, after: DefinitionPlace
    ) -> float:
        """
        :param before: A definition of the version before.
        :param after: A definition of the version after.
        :return: What :meth:`similarity` gives for them.
        """
        first, second = self.before_places[before], self.after_places[after]
        if first.is_function != second.is_function:
            return 0.0
        first_tokens = self.tokens_of(before, False)
        second_tokens = self.tokens_of(after, True)
        shorter, longer = sorted((len(first_tokens), len(second_tokens)))
        if shorter < self.levels.smallest:
            return 0.0
        if 2 * shorter / (shorter + longer) < self.levels.possible:
            return 0.0
        matcher = SequenceMatcher(None, first_tokens, second_tokens, autojunk=False)
        if matcher.quick_ratio() < self.levels.possible:
            return 0.0
        return matcher.ratio()
