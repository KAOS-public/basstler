"""
Finds the repositories a text names.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.github.repository import GitHubAddress, Repository

from basstler.regular_expression import (
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)


class MentionPart(StrEnum):
    """
    The parts of a text naming a repository.
    """

    ADDRESS = "address"
    """
    GitHub's address before the repository's name.
    """

    FULL_NAME = "full_name"
    """
    The repository as ``owner/name``.
    """

    THING_WITHIN = "thing_within"
    """
    What follows the name of a repository only: ``#`` and a number, or ``:`` and a plan.
    """


@dataclass(frozen=True, kw_only=True)
class RepositoryMentions:
    """
    The repositories one text names, as GitHub and plans write them.

    >>> text = "Use acme/parts#7 and/or https://github.com/acme/tools"
    >>> [str(named) for named in RepositoryMentions(text=text).repositories]
    ['acme/parts', 'acme/tools']
    """

    text: str
    """
    The text read.
    """

    known: tuple[Repository, ...] = ()
    """
    The repositories whose bare ``owner/name`` counts too, which alone could be any two
    words.
    """

    @property
    def repositories(self) -> tuple[Repository, ...]:
        """
        Each repository named, in the order of the text.
        """
        named = (
            Repository.parse(text=mention[MentionPart.FULL_NAME])
            for mention in self.pattern().compiled().finditer(self.text)
            if mention[MentionPart.ADDRESS]
            or mention[MentionPart.THING_WITHIN]
            or Repository.parse(text=mention[MentionPart.FULL_NAME]) in self.known
        )
        return tuple(dict.fromkeys(named))

    @classmethod
    def pattern(cls) -> RegularExpression:
        """
        :return: What matches every ``owner/name`` with what stands around it.
        """
        word = CharacterClass.WORD_CHARACTER
        address = RegularExpression.literal(text=f"{GitHubAddress.WEB}/")
        other_start = RegularExpression.negative_lookbehind(
            piece=CharacterSet.any_of(word, "./-")
        )
        thing_within = RegularExpression.either(
            RegularExpression.sequence("#", CharacterClass.DIGIT),
            RegularExpression.sequence(":", word),
        )
        return RegularExpression.sequence(
            RegularExpression.either(
                address.captured_as(group=MentionPart.ADDRESS), other_start
            ),
            cls.full_name().captured_as(group=MentionPart.FULL_NAME),
            thing_within.captured_as(group=MentionPart.THING_WITHIN).optional(),
        )

    @staticmethod
    def full_name() -> RegularExpression:
        """
        :return: What matches ``owner/name``, without the full stop ending a sentence.
        """
        word = CharacterClass.WORD_CHARACTER
        owner = CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "-")
        name_start = CharacterSet.any_of(word, ".-")
        return RegularExpression.sequence(
            owner.one_or_more(), "/", name_start.zero_or_more(), word
        )
