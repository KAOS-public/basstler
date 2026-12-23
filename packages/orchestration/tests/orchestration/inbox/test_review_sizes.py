"""
Tests for :mod:`basstler.orchestration.inbox.review_sizes`: the length of a review taken
from GitHub where its board does not say it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from basstler.github.client import GitHubResponse, HttpMethod
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.pull_request_record import PullRequestField
from basstler.github.repository import PullRequestReference, Repository
from basstler.orchestration.inbox.review_sizes import ReviewSizes
from basstler.orchestration.inbox.web_page import WebPage
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.github.pull_request_api import api_pull_request

from .conftest import BoardCase

HELLO = Repository(owner="octocat", name="hello")
"""
The repository the boards' reviews are in.
"""


@dataclass(kw_only=True)
class RecordingClient(PathAnsweringClient):
    """
    Keeps every path it was asked for.
    """

    asked_paths: list[str] = field(default_factory=list)
    """
    The paths, the first asked in front.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.asked_paths.append(path)
        return super().attempt_get(path=path)


class SilentClient(RecordingClient):
    """
    Gets no answer to anything.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.asked_paths.append(path)
        failure = GitHubUnreachableError(
            method=HttpMethod.GET, path=path, reason="no network"
        )
        return GitHubResponse(body=None, failure=failure)


@pytest.fixture
def github() -> RecordingClient:
    """
    :return: GitHub, knowing the size of pull request 21 alone.
    """
    reference = PullRequestReference(repository=HELLO, number=21)
    size = {PullRequestField.ADDITIONS: 40, PullRequestField.DELETIONS: 2}
    return RecordingClient(
        answers={
            HELLO.pull_request_path(number=21): api_pull_request(reference, size),
        }
    )


def test_a_review_s_size_is_taken_from_github_where_its_board_does_not_say_it(
    github: RecordingClient,
):
    """
    A size the board gives stays, and one GitHub does not tell stays not known.
    """
    boards = ReviewSizes(client=github).completed(boards=BoardCase.SIZES.boards())

    assert {
        row.identifier: row.content.lines for board in boards for row in board.items
    } == {
        "on-github": 42,
        "same-on-github": 42,
        "on-its-board": 7,
        "out-of-reach": None,
        "elsewhere": None,
        "question": None,
    }


def test_each_pull_request_is_asked_for_once(github: RecordingClient):
    """
    Only reviews without a size are asked for, one on two boards a single time.
    """
    ReviewSizes(client=github).completed(boards=BoardCase.SIZES.boards())

    assert sorted(github.asked_paths) == [
        HELLO.pull_request_path(number=number) for number in (21, 23)
    ]


def test_without_a_network_github_is_asked_only_once():
    """
    A run without a network does not wait for every pull request in turn.
    """
    github = SilentClient()
    boards = BoardCase.SIZES.boards()

    assert ReviewSizes(client=github).completed(boards=boards) == boards
    assert len(github.asked_paths) == 1


@pytest.mark.parametrize(
    ("url", "number"),
    [
        ("https://github.com/octocat/hello/pull/21/files#diff", 21),
        ("https://github.com/octocat/hello/issues/21", None),
        ("https://example.org/octocat/hello/pull/21", None),
        ("#21", None),
    ],
)
def test_only_a_pull_request_on_github_is_one_to_ask_for(url: str, number: int | None):
    """
    An issue, another site and an address without a site are none.
    """
    expected = (
        None
        if number is None
        else PullRequestReference(repository=HELLO, number=number)
    )

    assert WebPage(url=url).pull_request == expected
