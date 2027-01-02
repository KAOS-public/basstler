"""
Finds the repositories a text names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from basstler.github.repository import GitHubAddress, Repository
from basstler.regular_expression import (
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% what a mention is made of


class GitHubOwnPage(StrEnum):
    """
    The first part of the addresses of GitHub's own pages, which no account is named.
    """

    APPS = "apps"
    """
    The apps.
    """

    COLLECTIONS = "collections"
    """
    The collections of repositories.
    """

    ENTERPRISES = "enterprises"
    """
    An enterprise's pages.
    """

    FEATURES = "features"
    """
    What GitHub offers.
    """

    LOGIN = "login"
    """
    Signing in.
    """

    MARKETPLACE = "marketplace"
    """
    The marketplace.
    """

    ORGANIZATIONS = "orgs"
    """
    An organization's pages, such as its projects.
    """

    SEARCH = "search"
    """
    A search.
    """

    SETTINGS = "settings"
    """
    The reader's own settings.
    """

    SPONSORS = "sponsors"
    """
    An account's sponsors page.
    """

    STARS = "stars"
    """
    A user's starred repositories.
    """

    TOPICS = "topics"
    """
    The topics.
    """

    USERS = "users"
    """
    A user's pages, such as their projects.
    """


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


# %% the mentions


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
            self.repository_meant_by(mention=mention)
            for mention in self.pattern().compiled().finditer(self.text)
        )
        return tuple(
            dict.fromkeys(repository for repository in named if repository is not None)
        )

    def repository_meant_by(self, *, mention: re.Match[str]) -> Repository | None:
        """
        :param mention: A match of :meth:`pattern`.
        :return: The repository the text means there, ``None`` where it means another
            page of GitHub, a version of an interface or any two words.
        """
        repository = Repository.from_remote_url(
            url=f"{GitHubAddress.WEB}/{mention[MentionPart.FULL_NAME]}"
        )
        if repository.owner.lower() in GitHubOwnPage:
            return None
        if mention[MentionPart.ADDRESS] or repository in self.known:
            return repository
        is_version = self.version().compiled().fullmatch(repository.name) is not None
        if is_version or mention[MentionPart.THING_WITHIN] is None:
            return None
        return repository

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
    def version() -> RegularExpression:
        """
        :return: What matches the version in an interface's path, as in ``api/v2``.
        """
        return RegularExpression.sequence("v", CharacterClass.DIGIT.one_or_more())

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
