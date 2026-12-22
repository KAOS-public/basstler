"""
What was posted in the review of a pull request, as GitHub's REST API lists it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Annotated
from urllib.parse import urlencode

from pydantic import Field

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.rest_models import RestResponse
from basstler.github.review_models import Author
from basstler.github.web_url import AbsentAsEmpty, HasWebUrl
from basstler.json_model import ValidatedJSONModel
from basstler.upstream_reviews.readers import UpstreamRestRoute

# %% one post


class PostedWords(RestResponse, HasWebUrl):
    """
    Words posted on a pull request, whichever listing they come from.
    """

    author: Annotated[Author, Field(alias="user")]
    """
    Whoever posted them.
    """

    body: Annotated[str, AbsentAsEmpty()]
    """
    The words, empty for a review that only gives a verdict.
    """

    written_at: Annotated[datetime, Field(alias="created_at")]
    """
    When they were posted.
    """

    commit_hash: str | None = Field(default=None, kw_only=True)
    """
    The hash of the commit they were written at, ``None`` where the listing does not
    say.
    """


class PostedReview(PostedWords):
    """
    The body of a submitted review.
    """

    written_at: Annotated[datetime, Field(alias="submitted_at")]
    """
    When the review was submitted.
    """

    commit_hash: str | None = Field(default=None, alias="commit_id", kw_only=True)
    """
    The hash of the commit reviewed, absent once GitHub lost it.
    """


class PostedThreadComment(PostedWords):
    """
    A comment on a line of the change.
    """

    identifier: Annotated[int, Field(alias="id")]
    """
    Its number.
    """

    path: str
    """
    The file it is on.
    """

    quoted_code: Annotated[str, Field(alias="diff_hunk")]
    """
    The diff hunk it was written on.
    """

    commit_hash: str | None = Field(
        default=None, alias="original_commit_id", kw_only=True
    )
    """
    The hash of the commit it was written at.
    """

    answered_identifier: int | None = Field(
        default=None, alias="in_reply_to_id", kw_only=True
    )
    """
    The number of the comment opening its thread, absent on that comment.
    """

    @property
    def thread_identifier(self) -> int:
        """
        The number of the comment opening its thread, its own when it does.
        """
        return self.answered_identifier or self.identifier


# %% everything on one pull request


class ReviewedChange(RestResponse, ValidatedJSONModel):
    """
    Who opened a pull request, and how much it changes.
    """

    author: Annotated[Author, Field(alias="user")]
    """
    Whoever opened it.
    """

    additions: int
    """
    How many lines it adds.
    """

    deletions: int
    """
    How many lines it removes.
    """

    @property
    def changed_line_count(self) -> int:
        """
        How many lines it adds and removes.
        """
        return self.additions + self.deletions


@dataclass(frozen=True)
class PullRequestPosts:
    """
    Everything posted in the review of one pull request.
    """

    pull_request: PullRequestReference
    """
    The pull request.
    """

    change: ReviewedChange
    """
    Whose it is, and its size.
    """

    thread_comments: tuple[PostedThreadComment, ...]
    """
    The comments on its lines, oldest first.
    """

    on_whole_change: tuple[PostedWords, ...]
    """
    The bodies of its reviews and the comments below it.
    """

    @property
    def threads(self) -> Iterator[tuple[PostedThreadComment, ...]]:
        """
        Its review threads, each oldest comment first.
        """
        threads: defaultdict[int, list[PostedThreadComment]] = defaultdict(list)
        for comment in self.thread_comments:
            threads[comment.thread_identifier].append(comment)
        return map(tuple, threads.values())


# %% reading them


class ReviewerRole(StrEnum):
    """
    The words of GitHub's search naming what an account did on a pull request.
    """

    REVIEWED = "reviewed-by"
    COMMENTED = "commenter"


class FoundPullRequest(ValidatedJSONModel):
    """
    One pull request a search found.
    """

    number: int
    """
    Its number.
    """


class FoundPullRequests(RestResponse, ValidatedJSONModel):
    """
    One page of a search for pull requests.
    """

    items: tuple[FoundPullRequest, ...]
    """
    What the page holds.
    """


@dataclass(frozen=True)
class ReviewPostReader:
    """
    Reads what was posted in the reviews of one repository's pull requests.
    """

    github: GitHubReader
    """
    Answers for the repository.
    """

    repository: Repository
    """
    The repository.
    """

    reads_at_once: int = 8
    """
    How many pull requests are read side by side.
    """

    def search_path(self, account: GitHubAccount, role: ReviewerRole) -> str:
        """
        :param account: An account.
        :param role: What it did.
        :return: The REST path finding the pull requests it did that on.
        """
        query = urlencode(
            {
                "q": f"repo:{self.repository.full_name} type:pr {role}:{account.login}",
                "per_page": UpstreamRestRoute.page_size,
            }
        )
        return f"search/issues?{query}"

    def read_reviewed_by(self, account: GitHubAccount) -> list[PullRequestPosts]:
        """
        :param account: An account.
        :return: What was posted on every pull request it reviewed or commented on, by
            number.
        """
        numbers = {
            found.number
            for role in ReviewerRole
            for page in self.github.get_pages(self.search_path(account, role))
            for found in FoundPullRequests.from_json(page).items
        }
        with ThreadPoolExecutor(self.reads_at_once) as executor:
            return list(
                executor.map(
                    self.read,
                    (
                        PullRequestReference(self.repository, number)
                        for number in sorted(numbers)
                    ),
                )
            )

    def read(self, pull_request: PullRequestReference) -> PullRequestPosts:
        """
        :param pull_request: A pull request of :attr:`repository`.
        :return: What was posted on it.
        """
        route = UpstreamRestRoute(self.repository)
        number = pull_request.number
        return PullRequestPosts(
            pull_request,
            ReviewedChange.from_json(self.github.get(route.pull_request(number))),
            tuple(
                map(
                    PostedThreadComment.from_json,
                    self.github.get_entries(route.review_comments(number)),
                )
            ),
            (
                *(
                    PostedReview.from_json(review)
                    for review in self.github.get_entries(route.reviews(number))
                    if review["body"]
                ),
                *map(
                    PostedWords.from_json,
                    self.github.get_entries(
                        self.repository.issue_comments_path(number)
                    ),
                ),
            ),
        )
