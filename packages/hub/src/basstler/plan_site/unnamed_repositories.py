"""
Keeps repositories not known to be public unnamed in what a site build writes itself.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from types import TracebackType

from krrood.patterns.mixin import Mixin

from basstler.class_property import classproperty
from basstler.github.repository import Repository
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
)
from basstler.standard_streams import StandardStreamHandler

# %% the repositories


@dataclass(kw_only=True)
class UnnamedRepositories:
    """
    The repositories one build names nowhere but in a plan's own words, and those of
    them it had something to say about.
    """

    repositories: set[Repository] = field(default_factory=set)
    """
    The repositories not to name, empty on a site only its builder reads.
    """

    withheld: set[Repository] = field(default_factory=set)
    """
    Each repository something was left unsaid about, which readers are told the number
    of.
    """

    def include_any_of(self, *, repositories: Iterable[Repository]) -> bool:
        """
        :param repositories: The repositories something the build would write names.
        :return: Whether one of them is not to be named.
        """
        return not self.repositories.isdisjoint(repositories)

    def withhold(self, *, named: Iterable[Repository]) -> bool:
        """
        Note in :attr:`withheld` which of the repositories are not to be named.

        :param named: The repositories something the build would write names.
        :return: Whether it has to be left out, since it names one of those.
        """
        concerned = self.repositories.intersection(named)
        self.withheld |= concerned
        return bool(concerned)

    @classproperty
    def wording(cls) -> str:
        """
        What stands in a text for the name of a repository not to be named.
        """
        return "(a repository not named here)"

    def remove_names_from(self, *, text: str) -> str:
        """
        :param text: A text that may name repositories, also within an address.
        :return: The text with :attr:`wording` for each name not to be written.
        """
        if not self.repositories:
            return text
        return self.name_pattern().compiled().sub(self.wording, text)

    def name_pattern(self) -> RegularExpression:
        """
        :return: What matches the whole name of any of :attr:`repositories`, and not a
            longer name holding it.
        """
        name_character = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-")
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(piece=name_character),
            RegularExpression.either(
                *(repository.full_name for repository in self.repositories)
            ),
            RegularExpression.literal(text=".git").optional(),
            RegularExpression.negative_lookahead(
                piece=RegularExpression.sequence(
                    RegularExpression.literal(text=".").optional(), name_character
                )
            ),
        ).case_insensitive()


@dataclass(kw_only=True)
class HasUnnamedRepositories(Mixin):
    """
    Writes about repositories, some of which it may not name.
    """

    unnamed_repositories: UnnamedRepositories = field(
        default_factory=UnnamedRepositories
    )
    """
    The repositories not to name.
    """


# %% the build's log


@dataclass(eq=False, kw_only=True)
class UnnamedRepositoriesFilter(HasUnnamedRepositories, logging.Filter):
    """
    While entered, keeps the repositories' names out of what the package logs, since a
    published site's build log is public.
    """

    def __enter__(self) -> None:
        """
        Start filtering what every handler of the package's logger writes.
        """
        for handler in StandardStreamHandler.package_logger().handlers:
            handler.addFilter(self)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Stop filtering.
        """
        for handler in StandardStreamHandler.package_logger().handlers:
            handler.removeFilter(self)

    def filter(self, record: logging.LogRecord) -> logging.LogRecord:
        """
        :param record: The record about to be written.
        :return: The one to write instead, which names none of the repositories.
        """
        message = self.unnamed_repositories.remove_names_from(text=record.getMessage())
        return logging.makeLogRecord({**vars(record), "msg": message, "args": None})
