"""
The pages of pull requests, issues and anything else a row points at.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import pairwise
from urllib.parse import urlsplit

from basstler.github.repository import (
    GitHubAddress,
    PullRequestReference,
    Repository,
)


class NumberedPage(StrEnum):
    """
    The part of a GitHub address that a number of its repository follows.
    """

    PULL_REQUEST = "pull"
    """
    A pull request.
    """

    ISSUE = "issues"
    """
    An issue, or a pull request under an address GitHub forwards.
    """


@dataclass(frozen=True, kw_only=True)
class WebPage:
    """
    A page, the same one however its address is spelled.
    """

    url: str
    """
    The address as a row gives it.
    """

    @property
    def is_absolute(self) -> bool:
        """
        >>> WebPage(url="#12").is_absolute
        False

        Whether the address names its site, so that it means one page on every board.
        """
        return bool(urlsplit(self.url).netloc)

    @cached_property
    def number(self) -> str:
        """
        >>> WebPage(url="https://github.com/octocat/hello/pull/12/files").number
        '#12'

        The pull request's or issue's number, empty for any other page.
        """
        parts = urlsplit(self.url).path.split("/")
        numbers = (
            f"#{following}"
            for part, following in pairwise(parts)
            if part in set(NumberedPage) and following.isdigit()
        )
        return next(numbers, "")

    @property
    def pull_request(self) -> PullRequestReference | None:
        """
        The pull request on GitHub it is a page of, ``None`` for any other page.
        """
        parts = urlsplit(self.url)
        names = parts.path.strip("/").split("/")
        if (
            parts.netloc != urlsplit(GitHubAddress.WEB).netloc
            or names[2:3] != [NumberedPage.PULL_REQUEST]
            or not self.number
        ):
            return None
        return PullRequestReference(
            repository=Repository(owner=names[0], name=names[1]), number=int(names[3])
        )

    @property
    def address(self) -> str:
        """
        >>> WebPage(url="https://github.com/octocat/hello/pull/12/files").address
        'github.com/octocat/hello#12'
        >>> WebPage(url="https://example.org/plan/?id=1#top").address
        'example.org/plan?id=1#top'

        What every address of the page shares; two that differ after a ``?`` or ``#``
        are two pages, unless a number names the page.
        """
        parts = urlsplit(self.url)
        if not self.number:
            return (
                parts._replace(scheme="", path=parts.path.rstrip("/"))
                .geturl()
                .removeprefix("//")
            )
        owner, repository = parts.path.strip("/").split("/")[:2]
        return f"{parts.netloc}/{owner}/{repository}{self.number}"
