"""
The words and the code names in a text, by which a description is compared with files and
with earlier changes.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise

NAME_PUNCTUATION = "_./-"
"""
The characters a file, module or command name holds beside letters and digits.
"""

SHORTEST_WORD = 3
"""
How many letters a word has at least; shorter ones say nothing about a change.
"""

# %% one text


@dataclass(frozen=True, kw_only=True)
class Wording:
    """
    A text taken apart into words.
    """

    text: str
    """
    The text.
    """

    @cached_property
    def names(self) -> tuple[str, ...]:
        """
        The parts of the text without spaces or other separators, such as
        ``plan/model.py`` or ``PlanItem``, in their order.

        >>> Wording(text="Move `PlanItem` (plan/model.py).").names
        ('Move', 'PlanItem', 'plan/model.py')
        """
        spaced = "".join(
            character
            if character.isalnum() or character in NAME_PUNCTUATION
            else " "
            for character in self.text
        )
        stripped = (name.strip(NAME_PUNCTUATION) for name in spaced.split())
        return tuple(name for name in stripped if name)

    @cached_property
    def code_names(self) -> frozenset[str]:
        """
        The :attr:`names` that are written like code or quoted as such, which plain
        English words are not.

        >>> sorted(Wording(text="Move PlanItem out of `model` soon").code_names)
        ['PlanItem', 'model']
        """
        quoted = self.text.split("`")[1::2]
        return frozenset(
            name for name in self.names if self.is_written_like_code(name=name)
        ) | frozenset(name for text in quoted for name in Wording(text=text).names)

    @staticmethod
    def is_written_like_code(*, name: str) -> bool:
        """
        :param name: One of :attr:`names`.
        :return: Whether it joins several words, as only a name in code does.
        """
        return any(mark in name for mark in NAME_PUNCTUATION) or any(
            before.islower() and after.isupper() for before, after in pairwise(name)
        )

    @cached_property
    def words(self) -> Counter[str]:
        """
        How often the text holds each word, names taken apart and all in lower case.

        >>> sorted(Wording(text="PlanItem in plan_model.py").words)
        ['item', 'model', 'plan']
        """
        spaced = "".join(
            f" {after}"
            if before.islower() and after.isupper()
            else after
            if after.isalnum()
            else " "
            for before, after in pairwise(f" {self.text}")
        )
        return Counter(
            word for word in spaced.lower().split() if len(word) >= SHORTEST_WORD
        )


# %% comparing texts


@dataclass(frozen=True)
class WordRarity:
    """
    How much each word says, judged by how few of a collection of texts hold it.
    """

    texts: tuple[Wording, ...]
    """
    The texts.
    """

    @cached_property
    def text_counts(self) -> Counter[str]:
        """
        How many of the texts hold each word.
        """
        return Counter(word for text in self.texts for word in text.words)

    def weights(self, *, wording: Wording) -> dict[str, float]:
        """
        :param wording: A text.
        :return: How much each of its words says, scaled so the squares sum to one.
        """
        weights = {
            word: (1 + math.log(count))
            * math.log((1 + len(self.texts)) / (1 + self.text_counts[word]))
            for word, count in wording.words.items()
        }
        length = math.sqrt(sum(weight**2 for weight in weights.values()))
        return {word: weight / length for word, weight in weights.items() if weight}

    @cached_property
    def text_weights(self) -> tuple[dict[str, float], ...]:
        """
        :meth:`weights` of each of the texts.
        """
        return tuple(self.weights(wording=text) for text in self.texts)

    def similarities(self, *, wording: Wording) -> list[float]:
        """
        :param wording: A text.
        :return: How alike it and each of the texts are, from zero to one.
        """
        weights = self.weights(wording=wording)
        return [overlap(first=weights, second=other) for other in self.text_weights]


def overlap(*, first: Mapping[str, float], second: Mapping[str, float]) -> float:
    """
    :param first: Weights by key.
    :param second: Weights by key.
    :return: The sum, over the keys both hold, of the two weights' product.
    """
    shorter, longer = sorted((first, second), key=len)
    return sum(weight * longer[key] for key, weight in shorter.items() if key in longer)
