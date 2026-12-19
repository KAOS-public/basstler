"""
The comments a catalogue entry cites as its evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from basstler.github.repository import GitHubAddress, HasRepository, Repository
from basstler.github.wire_form import WireForm
from basstler.review_criteria.exceptions import MalformedCommentLinkError

# %% one comment


@dataclass(frozen=True)
class CommentLink(HasRepository):
    """
    A link to one comment on an issue or pull request of :attr:`repository`.
    """

    url: str
    """
    The issue's or pull request's page, anchored at the comment.
    """

    @classmethod
    def from_url(cls, url: str) -> CommentLink:
        """
        :param url: A link to a comment.
        :return: The comment it links to.
        :raises MalformedCommentLinkError: If *url* links to no comment on an issue or
            pull request.
        """
        page, _, anchor = url.partition("#")
        owner, _, within_owner = page.removeprefix(f"{GitHubAddress.WEB}/").partition(
            "/"
        )
        name, _, _ = within_owner.partition("/")
        repository = Repository(owner, name)
        number = page.rpartition("/")[2]
        if (
            not anchor
            or not number.isdecimal()
            or page
            not in (
                repository.pull_request_url(int(number)),
                repository.issue_url(int(number)),
            )
        ):
            raise MalformedCommentLinkError(url)
        return cls(repository, url)


# %% its form in a catalogue


class CommentUrl(WireForm[CommentLink]):
    """
    A comment written as its link.
    """

    def read(self, value: Any, read: HasRepository | None) -> CommentLink:
        return CommentLink.from_url(value)

    def write(self, owned: CommentLink) -> str:
        return owned.url
