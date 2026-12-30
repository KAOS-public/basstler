"""
The comments a catalogue entry cites as its evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from basstler.github.repository import GitHubAddress, HasRepository, Repository
from basstler.github.web_url import HasWebUrl
from basstler.github.wire_form import WireForm
from basstler.review_criteria.exceptions import MalformedCommentLinkError

# %% one comment


class CommentAnchor(StrEnum):
    """
    The anchors GitHub gives a comment on its issue's or pull request's page, each
    followed by the comment's number.
    """

    COMMENT = "issuecomment-"
    """
    A comment on the conversation of an issue or pull request.
    """

    REVIEW_COMMENT = "discussion_r"
    """
    A comment of a review, on a line of the change.
    """

    REVIEW = "pullrequestreview-"
    """
    The body of a review.
    """


class CommentLink(HasRepository, HasWebUrl):
    """
    A link to one comment on an issue or pull request of :attr:`repository`: the issue's
    or pull request's page, anchored at the comment by a :class:`CommentAnchor`.
    """

    @classmethod
    def from_url(cls, *, url: str) -> CommentLink:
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
        repository = Repository(owner=owner, name=name)
        number = page.rpartition("/")[2]
        comment_number = next(
            (
                anchor.removeprefix(kind)
                for kind in CommentAnchor
                if anchor.startswith(kind)
            ),
            "",
        )
        if (
            not comment_number.isdecimal()
            or not number.isdecimal()
            or page
            not in (
                repository.pull_request_url(number=int(number)),
                repository.issue_url(number=int(number)),
            )
        ):
            raise MalformedCommentLinkError(web_url=url)
        return cls(repository=repository, web_url=url)


# %% its form in a catalogue


@dataclass(frozen=True, kw_only=True)
class CommentUrl(WireForm[CommentLink]):
    """
    A comment written as its link.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> CommentLink:
        return CommentLink.from_url(url=value)

    def write(self, *, owned: CommentLink) -> str:
        return owned.web_url
