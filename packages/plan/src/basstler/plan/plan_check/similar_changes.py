"""
Which landed changes are most like a plan's items, for a reader to compare.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache, cached_property

from basstler.plan.plan_check.code_names import CodeName
from basstler.plan.plan_check.default_branch import DefaultBranch, LandedChange
from basstler.plan.plan_check.finding import Evidence, SimilarChange
from basstler.plan.plan_check.written_plans import WrittenItem
from basstler.regular_expression import (
    Anchor,
    CharacterRange,
    RegularExpression,
)

LONGEST_MESSAGE = 6000
"""
How many characters of a change's commit messages are compared.
"""

# %% comparing texts


@dataclass(frozen=True, kw_only=True)
class WordWeights:
    """
    How much each word tells one text from the others it is among: the inverse document
    frequency.
    """

    documents: tuple[Counter[str], ...]
    """
    The words of each text, counted.
    """

    @staticmethod
    @cache
    def word_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of a word, or of one word within a name in camel case.
        """
        return RegularExpression.either(
            RegularExpression.sequence(
                CharacterRange.ASCII_UPPERCASE_LETTER.zero_or_more(),
                CharacterRange.ASCII_LOWERCASE_LETTER.one_or_more(),
            ),
            CharacterRange.ASCII_UPPERCASE_LETTER.one_or_more(),
        ).compiled()

    @staticmethod
    @cache
    def ending_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of the endings that make other forms of a word.
        """
        return RegularExpression.sequence(
            RegularExpression.either("ing", "ed", "es", "s"), Anchor.LINE_END
        ).compiled()

    @classmethod
    def words(cls, *, text: str) -> Counter[str]:
        """
        >>> WordWeights.words(text="Ports the OvenDoor, see https://a.example/door")
        Counter({'port': 1, 'the': 1, 'oven': 1, 'door': 1, 'see': 1})

        :param text: A text.
        :return: Its words of three letters or more, without their endings, counted.
        """
        found = cls.word_pattern().findall(CodeName.address_pattern().sub(" ", text))
        return Counter(
            cls.ending_pattern().sub("", word.casefold())
            for word in found
            if len(word) > 2
        )

    @cached_property
    def document_frequency(self) -> Counter[str]:
        """
        How many of the texts hold each word.
        """
        return Counter(word for document in self.documents for word in document)

    def vector(self, *, words: Counter[str]) -> dict[str, float]:
        """
        :param words: A text's words, counted.
        :return: The weight of each, together of length one.
        """
        weights = {
            word: (1 + math.log(count))
            * math.log((len(self.documents) + 1) / (self.document_frequency[word] + 1))
            for word, count in words.items()
        }
        length = math.hypot(*weights.values()) or 1.0
        return {word: weight / length for word, weight in weights.items()}

    @staticmethod
    def similarity(*, first: dict[str, float], second: dict[str, float]) -> float:
        """
        :param first: A text's :meth:`vector`.
        :param second: Another's.
        :return: Their cosine: 1 for the same words, 0 for none in common.
        """
        return sum(weight * second.get(word, 0.0) for word, weight in first.items())


# %% the items to read


@dataclass(frozen=True, kw_only=True)
class ComparedChange:
    """
    A landed change, and how much an item is like it.
    """

    item: WrittenItem
    """
    The item.
    """

    change: LandedChange
    """
    The change.
    """

    similarity: float
    """
    How alike their words are, from 0 to 1.
    """


@dataclass(frozen=True, kw_only=True)
class ReadingList:
    """
    The items most like a change that landed after they were written.
    """

    default_branch: DefaultBranch
    """
    The branch the changes are on.
    """

    def changes_to_read(
        self, *, items: Sequence[WrittenItem]
    ) -> tuple[SimilarChange, ...]:
        """
        :param items: Items nobody started.
        :return: Each that shares words with a change that landed after it, with the
            change most like it, the most alike first.
        """
        if not items:
            return ()
        changes = self.default_branch.changes_since(
            moment=min(item.written_at for item in items)
        )
        with ThreadPoolExecutor() as executor:
            documents = tuple(executor.map(self.words_of_change, changes))
        weights = WordWeights(documents=documents)
        vectors = [weights.vector(words=document) for document in documents]
        most_alike = []
        for item in items:
            text = " ".join([item.title.text] * 2 + [item.item.notes])
            vector = weights.vector(words=WordWeights.words(text=text))
            compared = [
                ComparedChange(
                    item=item,
                    change=change,
                    similarity=WordWeights.similarity(first=vector, second=other),
                )
                for change, other in zip(changes, vectors, strict=True)
                if change.landed_at > item.written_at
            ]
            closest = max(compared, key=self.similarity_of, default=None)
            if closest is not None and closest.similarity > 0:
                most_alike.append(closest)
        return tuple(
            self.side_by_side(compared=compared)
            for compared in sorted(most_alike, key=self.similarity_of, reverse=True)
        )

    @staticmethod
    def similarity_of(compared: ComparedChange) -> float:
        """
        :param compared: An item and a change.
        :return: What such pairs are ordered by.
        """
        return compared.similarity

    def words_of_change(self, change: LandedChange) -> Counter[str]:
        """
        :param change: A change on the default branch.
        :return: The words of its title, which count four times, and of its messages.
        """
        messages = self.default_branch.messages_of(change=change)[:LONGEST_MESSAGE]
        return WordWeights.words(text=" ".join([change.title] * 4 + [messages]))

    def side_by_side(self, *, compared: ComparedChange) -> SimilarChange:
        """
        :param compared: An item and the change most like it.
        :return: Both as a reader sees them.
        """
        item = compared.item
        return SimilarChange(
            part=item.reference_text,
            evidence=(
                Evidence(
                    quote=f"{item.title.text}. {item.item.notes}",
                    identity=item.reference_text,
                ),
                self.default_branch.evidence_of(change=compared.change),
            ),
        )
