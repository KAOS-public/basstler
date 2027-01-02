"""
Keeps repositories not known to be public unnamed in what a site build writes itself.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from types import TracebackType

from krrood.patterns.mixin import Mixin

from basstler.github.repository import Repository
from basstler.github.repository_mentions import RepositoryMentions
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

    def withhold(self, *, named: Iterable[Repository]) -> bool:
        """
        Note in :attr:`withheld` which of the repositories are not to be named.

        :param named: The repositories something the build would write names.
        :return: Whether it has to be left out, since it names one of those.
        """
        concerned = self.repositories.intersection(named)
        self.withheld |= concerned
        return bool(concerned)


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
    While entered, keeps every line that names one of the repositories out of what the
    package logs, since a published site's build log is public.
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

    def filter(self, record: logging.LogRecord) -> bool:
        """
        :param record: The record about to be written.
        :return: Whether it names none of the repositories.
        """
        mentions = RepositoryMentions(
            text=record.getMessage(),
            known=tuple(self.unnamed_repositories.repositories),
        )
        return not self.unnamed_repositories.withhold(named=mentions.repositories)
