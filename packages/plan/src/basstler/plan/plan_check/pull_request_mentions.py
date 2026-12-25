"""
The pull request numbers a text names, and whose they are.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from basstler.github.repository import Repository
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% one number


class MentionGroup(StrEnum):
    """
    The parts of a mention.
    """

    LINKED_REPOSITORY = "linked_repository"
    """
    The repository a link leads to.
    """

    LINKED_NUMBER = "linked_number"
    """
    The number a link leads to.
    """

    WORD_BEFORE = "word_before"
    """
    The word before the number.
    """

    ATTACHED = "attached"
    """
    What stands right before the ``#``, as another repository's name does.
    """

    NUMBER = "number"
    """
    The digits after the ``#``.
    """


class PullRequestWord(StrEnum):
    """
    The words with a capital that say only that a number follows.
    """

    ONE = "PR"
    """
    A pull request.
    """

    SEVERAL = "PRs"
    """
    Pull requests.
    """


class HoldingWord(StrEnum):
    """
    The beginnings of the words by which a sentence makes work hang on other work.
    """

    WAIT = "wait"
    """
    As in *waits for*.
    """

    BLOCK = "block"
    """
    As in *blocked by*.
    """

    DEPEND = "depend"
    """
    As in *depends on*.
    """

    START = "start"
    """
    As in *starts when*.
    """

    BEFORE = "before"
    """
    Something comes first.
    """

    AFTER = "after"
    """
    Something comes later.
    """

    UNTIL = "until"
    """
    Something is left undone up to then.
    """

    ONCE = "once"
    """
    Something is done then.
    """

    LAND = "land"
    """
    As in *lands first*.
    """

    NEED = "need"
    """
    As in *needs it first*.
    """

    REQUIRE = "require"
    """
    As in *requires*.
    """

    PENDING = "pending"
    """
    As in *pending its merge*.
    """

    ON_HOLD = "on hold"
    """
    The word *holds* alone mostly says that something contains another.
    """

    STACKED = "stacked"
    """
    As in *stacked on*.
    """

    FOLLOW = "follow"
    """
    As in *follows*.
    """

    WHEN = "when"
    """
    Something is done then.
    """

    AS_SOON_AS = "as soon as"
    """
    Something is done then.
    """

    EXISTS_ONLY_ON = "exists only on"
    """
    What the item builds on has not landed anywhere else.
    """

    FOLDED = "folded"
    """
    The other work holds this, as in *folded into*.
    """

    ABSORBED = "absorbed"
    """
    The other work holds this, as in *absorbed by*.
    """

    @classmethod
    def is_in(cls, *, text: str) -> bool:
        """
        >>> [HoldingWord.is_in(text=text) for text in ("Waits for flour.", "A concept.")]
        [True, False]

        :param text: A text.
        :return: Whether a word of it begins with one of these.
        """
        pattern = RegularExpression.sequence(
            Anchor.WORD_BOUNDARY, RegularExpression.either(*cls)
        )
        return pattern.case_insensitive().compiled().search(text) is not None


UPSTREAM = "upstream"
"""
The word that makes any number of its sentence one of the repository this was forked
from.
"""


@dataclass(frozen=True, kw_only=True)
class PullRequestMention:
    """
    A pull request's number as a text names it.
    """

    number: int
    """
    The number.
    """

    repository_text: str = ""
    """
    The repository written with it, empty for a bare number.
    """

    word_before: str = ""
    """
    The word before a bare number, empty where there is none.
    """

    opens_text: bool = False
    """
    Whether the text begins with that word, so its capital says nothing.
    """

    @classmethod
    @cache
    def pattern(cls) -> RegularExpression:
        """
        :return: The pattern of a number or of a link to a pull request, with the word
            before it.
        """
        name = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, ".-").one_or_more()
        link = RegularExpression.sequence(
            "https://github.com/",
            RegularExpression.sequence(name, "/", name).captured_as(
                group=MentionGroup.LINKED_REPOSITORY
            ),
            RegularExpression.either("/pull/", "/issues/"),
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=MentionGroup.LINKED_NUMBER
            ),
        )
        number = RegularExpression.sequence(
            RegularExpression.sequence(
                CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_'./-")
                .one_or_more()
                .captured_as(group=MentionGroup.WORD_BEFORE),
                Separator.SPACE,
            ).optional(),
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "./-")
            .zero_or_more()
            .captured_as(group=MentionGroup.ATTACHED),
            "#",
            CharacterClass.DIGIT.one_or_more().captured_as(group=MentionGroup.NUMBER),
            Anchor.WORD_BOUNDARY,
        )
        return RegularExpression.either(link, number)

    @classmethod
    def from_match(cls, *, match: re.Match[str]) -> PullRequestMention:
        """
        :param match: Where a pattern holding :meth:`pattern` matched.
        :return: The number it names.
        """
        if match[MentionGroup.LINKED_NUMBER] is not None:
            return cls(
                number=int(match[MentionGroup.LINKED_NUMBER]),
                repository_text=match[MentionGroup.LINKED_REPOSITORY],
            )
        return cls(
            number=int(match[MentionGroup.NUMBER]),
            repository_text=match[MentionGroup.ATTACHED].strip("./-"),
            word_before=match[MentionGroup.WORD_BEFORE] or "",
            opens_text=match.start() == 0,
        )

    @classmethod
    def all_in(cls, *, text: str) -> Iterator[PullRequestMention]:
        """
        >>> text = "After #5 and cook/courier#7, as https://github.com/a/b/pull/8 says"
        >>> [mention.text for mention in PullRequestMention.all_in(text=text)]
        ['#5', 'cook/courier#7', 'a/b#8']

        :param text: A text.
        :return: Every number it names.
        """
        for match in cls.pattern().compiled().finditer(text):
            yield cls.from_match(match=match)

    @property
    def text(self) -> str:
        """
        The number as written, with what may name its repository.
        """
        before = f"{self.word_before} " if self.word_before_may_name_repository else ""
        return f"{before}{self.repository_text}#{self.number}"

    @property
    def word_before_may_name_repository(self) -> bool:
        """
        Whether the word before is more than a word of the sentence: a name, or whose
        the number is.
        """
        word = self.word_before
        if word in set(PullRequestWord) or HoldingWord.is_in(text=word):
            return False
        lettering = word[:1].casefold() + word[1:] if self.opens_text else word
        return lettering != word.casefold() or not {"'", "/"}.isdisjoint(word)

    @property
    def is_plain(self) -> bool:
        """
        Whether nothing but what says that a number follows stands before the number.
        """
        return self.word_before in {"", *PullRequestWord}


# %% whose it is


@dataclass(frozen=True, kw_only=True)
class RepositoryNames:
    """
    What texts call a repository and the others they speak of.
    """

    own: Repository
    """
    The repository a bare number is meant for.
    """

    others: frozenset[Repository]
    """
    The other repositories the plans land work in.
    """

    @staticmethod
    def initials(*, repository: Repository) -> str:
        """
        >>> repository = Repository.parse(text="cook/bread_and_butter")
        >>> RepositoryNames.initials(repository=repository)
        'BAB'

        :param repository: A repository.
        :return: The first letters of its name's words, as an abbreviation has them.
        """
        words = repository.name.replace("-", "_").split("_")
        return "".join(word[:1] for word in words).upper()

    @property
    def other_names(self) -> frozenset[str]:
        """
        What a word naming one of :attr:`others` may be.
        """
        names = {repository.name for repository in self.others}
        initials = {self.initials(repository=repository) for repository in self.others}
        return frozenset(names | {text for text in initials if len(text) > 2})

    def certainly_owns(self, *, mention: PullRequestMention, sentence: str) -> bool:
        """
        :param mention: A number.
        :param sentence: The sentence naming it.
        :return: Whether it can only be meant for :attr:`own`.
        """
        own_names = {self.own.full_name, *({self.own.name} - self.other_names)}
        if mention.repository_text:
            return mention.repository_text in own_names
        if mention.word_before_may_name_repository:
            return mention.word_before in own_names
        word = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").one_or_more()
        return {*self.other_names, UPSTREAM}.isdisjoint(
            word.compiled().findall(sentence)
        )
