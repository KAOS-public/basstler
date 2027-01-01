"""
One run asks GitHub for each thing once.
"""

from __future__ import annotations

from http import HTTPStatus

import pytest

from basstler.github.client import GitHubPath, GitHubRestClient
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.remembering_client import RememberingGitHubClient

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
