"""
One run asks GitHub for each thing once.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from http import HTTPStatus

import pytest

from basstler.github.client import GitHubPath, GitHubRestClient
from basstler.github.constants import MergeableState
from basstler.github.exceptions import GitHubRequestFailed, GitHubRequestTimedOut
from basstler.github.pull_request_record import PullRequestField
from basstler.github.remembering_client import RememberingGitHubClient

from basstler_testing.silent_server import silent_server

from .api_stand_in import CannedResponse, RequestLine

USER = RequestLine.get(target=GitHubPath.AUTHENTICATED_USER)
"""
A read of one thing.
"""

LISTING = RequestLine.get(target="/repos/owner/name/issues?state=all")
"""
A read of a listing.
"""


@pytest.fixture
def remembering_client(api_server):
    """
    :return: A client asking the stand-in.
    """
    return RememberingGitHubClient(
        client=GitHubRestClient(token="a-token", api_root=api_server.root)
    )


def test_a_thing_read_twice_is_asked_for_once(api_server, remembering_client):
    """
    The second read of a path has the first one's answer, whatever GitHub says by then.
    """
    body = {"login": "someone"}
    api_server.queued_responses[str(USER)] = [CannedResponse(body=body)]

    answers = [remembering_client.get(path=USER.target) for _ in range(2)]

    assert answers == [body, body]
    assert len(api_server.requests) == 1


def test_a_listing_read_twice_is_asked_for_once(api_server, remembering_client):
    """
    Every page of a listing is asked for once.
    """
    first, second = [{"number": 1}], [{"number": 2}]
    api_server.responses[str(LISTING.page(number=1))] = CannedResponse(
        body=first, next_page_link=True
    )
    api_server.responses[str(LISTING.page(number=2))] = CannedResponse(body=second)

    listings = [remembering_client.get_pages(path=LISTING.target) for _ in range(2)]

    assert listings == [[first, second], [first, second]]
    assert len(api_server.requests) == 2


def test_a_refusal_is_remembered_too(api_server, remembering_client):
    """
    A path GitHub refused is refused again without asking.
    """
    for _ in range(2):
        with pytest.raises(GitHubRequestFailed) as refused:
            remembering_client.get(path=USER.target)
        assert refused.value.status == HTTPStatus.NOT_FOUND

    assert len(api_server.requests) == 1


# %% what may change within the run


PULL_REQUEST = RequestLine.get(target="/repos/owner/name/pulls/7")
"""
A read of a pull request on its own.
"""


def test_whether_it_conflicts_is_asked_again_until_github_knows(
    api_server, remembering_client
):
    """
    GitHub answers that it does not know while it finds out.
    """
    bodies = [
        {PullRequestField.MERGEABLE_STATE.key: state.value}
        for state in (
            MergeableState.UNKNOWN,
            MergeableState.DIRTY,
            MergeableState.CLEAN,
        )
    ]
    api_server.queued_responses[str(PULL_REQUEST)] = [
        CannedResponse(body=body) for body in bodies
    ]

    answers = [remembering_client.get(path=PULL_REQUEST.target) for _ in range(3)]

    unknown, conflicting, _ = bodies
    assert answers == [unknown, conflicting, conflicting]


def test_a_read_that_got_no_answer_in_time_is_asked_again(
    api_server, remembering_client
):
    """
    One slow moment says nothing about the next.
    """
    body = {"login": "someone"}
    api_server.responses[str(USER)] = CannedResponse(body=body)
    with silent_server() as port:
        quick = replace(
            remembering_client.client,
            api_root=f"http://127.0.0.1:{port}",
            request_timeout=timedelta(seconds=0.2),
        )
        client = replace(remembering_client, client=quick)
        first = client.attempt_get(path=USER.target)
    client.client = remembering_client.client

    assert type(first.failure) is GitHubRequestTimedOut
    assert client.get(path=USER.target) == body


# %% many reads


@pytest.fixture
def many_reads_client() -> GitHubRestClient:
    """
    :return: What asks GitHub for a run of many reads.
    """
    return replace(RememberingGitHubClient.for_many_reads().client, token="a-token")


def test_many_reads_wait_once_a_minute_has_as_many_as_github_allows(
    api_server, many_reads_client
):
    """
    GitHub documents 900 reads a minute.
    """
    api_server.responses[str(USER)] = CannedResponse(body={"login": "someone"})
    pace = many_reads_client.pace
    sleeps = []
    pace.clock, pace.sleep = lambda: 0.0, sleeps.append
    for _ in range(pace.requests_per_minute):
        pace.wait_for_turn()
    assert sleeps == []

    replace(many_reads_client, api_root=api_server.root).get(path=USER.target)

    assert pace.requests_per_minute < 900
    assert sleeps == [timedelta(minutes=1).total_seconds()]


def test_many_reads_ask_again_after_one_that_timed_out(many_reads_client):
    """
    One slow answer is no reason to throw away the thousands read already.
    """
    policy = replace(many_reads_client.retry_policy, first_delay=timedelta())
    with silent_server() as port:
        response = replace(
            many_reads_client,
            api_root=f"http://127.0.0.1:{port}",
            request_timeout=timedelta(seconds=0.2),
            retry_policy=policy,
        ).attempt_get(path=USER.target)

    assert type(response.failure) is GitHubRequestTimedOut
    assert len(response.waits) == policy.retries
