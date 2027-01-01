"""
Tests for the owned GitHub REST client: authentication, paging by page number, writes,
refusals and where its credential comes from.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from http import HTTPStatus
from http.client import InvalidURL
from typing import Any

import pytest

from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.credential_origin import CredentialOrigin
from basstler.environment import GitHubCredentialVariable
from basstler.github.client import (
    GitHubResponse,
    GitHubRestClient,
    HttpMethod,
    RequestPace,
    ResponseStore,
    RetryPolicy,
    UnauthenticatedGitHubRestClient,
    ResponseHeader,
)
from basstler.github.constants import GitHubExecutable
from basstler.github.credential import CredentialProvider, GitHubCredential
from basstler.github.exceptions import (
    GitHubCredentialRejected,
    GitHubCredentialUnavailableError,
    GitHubRateLimitReached,
    GitHubRepositoryMoved,
    GitHubRequestFailed,
    GitHubRequestTimedOut,
    GitHubUnreachableError,
)
from basstler.github.issue import IssueComment
from basstler.github.label import LabelReplacement
from basstler.github.repository import Repository

from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.github.posts import SummaryAndDetailsPost
from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.silent_server import silent_server
from .api_stand_in import (
    CannedResponse,
    ReceivedRequest,
    RecordingApiServer,
    RequestLine,
)

TOKEN = "example-token"
REPOSITORY = Repository(owner="example-owner", name="example-repo")
LISTING = RequestLine.get(target=f"/{REPOSITORY.api_path}/pulls?state=open&per_page=2")
USER = RequestLine.get(target="/user")
MISSING_PULL_REQUEST_PATH = f"/{REPOSITORY.pull_request_path(number=404)}"
COMMENT = IssueComment(
    repository=REPOSITORY, number=1, body=SummaryAndDetailsPost(summary="a comment")
)
COMMENTS = RequestLine(method=COMMENT.method, target=f"/{COMMENT.path}")
MOVED = CannedResponse(
    body={
        "message": "Moved Permanently",
        "url": "https://api.github.com/repositories/1/pulls",
    },
    status=HTTPStatus.MOVED_PERMANENTLY,
)
"""
What GitHub answers a path naming a repository by the name it had before it moved.
"""


class StubEnvironmentVariable(StrEnum):
    """
    The knob the ``gh`` stub reads for ``gh auth token``.
    """

    AUTH_TOKEN = "STUB_GH_AUTH_TOKEN"


# %% fixtures


@pytest.fixture
def client(api_server):
    """:return: A client of :func:`api_server`, authenticated with the test token."""
    return GitHubRestClient(token=TOKEN, api_root=api_server.root)


# %% reading


def test_a_read_authenticates_with_the_token_and_returns_the_body(api_server, client):
    """
    A read authenticates with the token and returns the body.
    """
    body = {"login": "example-login"}
    api_server.responses["GET /user"] = CannedResponse(body=body)

    assert client.get(path="/user") == body
    assert api_server.requests == [
        ReceivedRequest(
            method=HttpMethod.GET,
            target="/user",
            authorization=f"Bearer {TOKEN}",
            body=None,
        )
    ]


def test_a_path_without_a_leading_slash_reads_the_same_resource(api_server, client):
    """
    A path without a leading slash reads the same resource.
    """
    body = {"number": 7}
    api_server.responses[
        str(RequestLine.get(target=f"/{REPOSITORY.pull_request_path(number=7)}"))
    ] = CannedResponse(body=body)

    assert client.get(path=REPOSITORY.pull_request_path(number=7)) == body


def test_paging_asks_for_each_page_by_number_until_no_next_page_is_linked(
    api_server, client
):
    """
    Paging asks for each page by number until no next page is linked.
    """
    first, second = [{"number": 1}, {"number": 2}], [{"number": 3}]
    api_server.responses[str(LISTING.page(number=1))] = CannedResponse(
        body=first, next_page_link=True
    )
    api_server.responses[str(LISTING.page(number=2))] = CannedResponse(body=second)

    assert client.get_pages(path=LISTING.target) == [first, second]
    assert [request.target for request in api_server.requests] == [
        LISTING.page(number=1).target,
        LISTING.page(number=2).target,
    ]


def test_paging_a_path_with_no_query_adds_the_page_as_the_only_parameter(
    api_server, client
):
    """
    Paging a path with no query adds the page as the only parameter.
    """
    page = {"total_count": 0, "check_runs": []}
    api_server.responses["GET /repos/o/r/commits/abc/check-runs?page=1"] = (
        CannedResponse(body=page)
    )

    assert client.get_pages(path="/repos/o/r/commits/abc/check-runs") == [page]


# %% reads asked only if changed


ENTITY_TAG = 'W/"example-entity-tag"'
"""
The ``ETag`` the stand-in tags a stored answer with.
"""


@pytest.fixture
def storing_client(api_server):
    """
    :return: A client that keeps every tagged answer in a response store.
    """
    return GitHubRestClient(
        token=TOKEN, api_root=api_server.root, response_store=ResponseStore()
    )


def test_a_read_resends_the_entity_tag_of_its_stored_answer(api_server, storing_client):
    """
    A second read of a path asks GitHub to answer only if it changed since the first.
    """
    api_server.responses[str(USER)] = CannedResponse(
        body={"login": "example-login"}, entity_tag=ENTITY_TAG
    )

    storing_client.get(path=USER.target)
    storing_client.get(path=USER.target)

    assert [request.entity_tag for request in api_server.requests] == [
        None,
        ENTITY_TAG,
    ]


def test_a_read_answered_not_modified_returns_the_stored_body(
    api_server, storing_client
):
    """
    A 304 is answered with the body stored from the earlier read.
    """
    body = {"login": "example-login"}
    api_server.queued_responses[str(USER)] = [
        CannedResponse(body=body, entity_tag=ENTITY_TAG)
    ]
    api_server.responses[str(USER)] = CannedResponse(
        body=None, status=HTTPStatus.NOT_MODIFIED
    )

    storing_client.get(path=USER.target)

    assert storing_client.get(path=USER.target) == body


def test_a_page_answered_not_modified_still_links_its_next_page(
    api_server, storing_client
):
    """
    An unchanged page of a listing is still followed by the page after it.
    """
    first, second = [{"number": 1}], [{"number": 2}]
    api_server.queued_responses[str(LISTING.page(number=1))] = [
        CannedResponse(body=first, next_page_link=True, entity_tag=ENTITY_TAG)
    ]
    api_server.responses[str(LISTING.page(number=1))] = CannedResponse(
        body=None, status=HTTPStatus.NOT_MODIFIED
    )
    api_server.responses[str(LISTING.page(number=2))] = CannedResponse(body=second)

    storing_client.get_pages(path=LISTING.target)

    assert storing_client.get_pages(path=LISTING.target) == [first, second]


def test_the_store_records_the_reads_answered_as_unchanged(api_server, storing_client):
    """
    Only the reads GitHub answered with 304 are recorded.
    """
    api_server.queued_responses[str(USER)] = [
        CannedResponse(body={"login": "example-login"}, entity_tag=ENTITY_TAG)
    ]
    api_server.responses[str(USER)] = CannedResponse(
        body=None, status=HTTPStatus.NOT_MODIFIED
    )

    for _ in range(3):
        storing_client.get(path=USER.target)

    assert storing_client.response_store.unchanged_reads == [USER.target, USER.target]


def test_a_client_without_a_response_store_never_reads_conditionally(
    api_server, client
):
    """
    Without a store, every read is unconditional, as before.
    """
    api_server.responses[str(USER)] = CannedResponse(
        body={"login": "example-login"}, entity_tag=ENTITY_TAG
    )

    client.get(path=USER.target)
    client.get(path=USER.target)

    assert [request.entity_tag for request in api_server.requests] == [None, None]


def test_a_response_store_read_back_from_its_file_answers_an_unchanged_read(
    api_server, storing_client, tmp_path
):
    """
    A store written by one run answers the next run's unchanged read.
    """
    body = {"login": "example-login"}
    api_server.queued_responses[str(USER)] = [
        CannedResponse(body=body, entity_tag=ENTITY_TAG)
    ]
    api_server.responses[str(USER)] = CannedResponse(
        body=None, status=HTTPStatus.NOT_MODIFIED
    )
    store_file = tmp_path / "responses.json"
    storing_client.get(path=USER.target)
    storing_client.response_store.write_to(file=store_file)

    next_run_client = GitHubRestClient(
        token=TOKEN,
        api_root=api_server.root,
        response_store=ResponseStore.from_file(file=store_file),
    )

    assert next_run_client.get(path=USER.target) == body


def test_a_response_store_whose_file_is_missing_starts_empty(tmp_path):
    """
    The first build, with no stored answers, starts from an empty store.
    """
    assert ResponseStore.from_file(file=tmp_path / "missing.json") == ResponseStore()


# %% writing


def test_a_write_sends_its_payload_and_returns_the_body(api_server, client):
    """
    A write sends its payload and returns the body.
    """
    created = {"html_url": "https://github.com/o/r/pull/1#issuecomment-1"}
    api_server.responses[str(COMMENTS)] = CannedResponse(
        body=created, status=HTTPStatus.CREATED
    )

    assert client.send(write=COMMENT) == created
    assert api_server.requests[0].body == COMMENT.to_json()


def test_a_write_is_sent_with_its_own_method_to_its_own_path(api_server, client):
    """
    The write alone decides where it goes and how.
    """
    api_server.responses[str(COMMENTS)] = CannedResponse(
        body={}, status=HTTPStatus.CREATED
    )

    client.send(write=COMMENT)

    received = api_server.requests[0]
    assert (received.method, received.target) == (COMMENTS.method, COMMENTS.target)


def test_a_write_answered_with_no_content_returns_none(api_server, client):
    """
    A write answered with no content returns none.
    """
    replacement = LabelReplacement(repository=REPOSITORY, number=1, labels=[])
    api_server.responses[f"{replacement.method} /{replacement.path}"] = CannedResponse(
        body=None, status=HTTPStatus.NO_CONTENT
    )

    assert client.send(write=replacement) is None


# %% asking again after a server error


@pytest.fixture
def quick_client(api_server):
    """
    :return: A client that asks again without waiting between the attempts.
    """
    return GitHubRestClient(
        token=TOKEN,
        api_root=api_server.root,
        retry_policy=RetryPolicy(first_delay=timedelta(0)),
    )


def test_a_read_answered_with_a_server_error_is_asked_again(api_server, quick_client):
    """
    A read answered with a server error is asked again.
    """
    body = {"state": "pending"}
    api_server.queued_responses[str(USER)] = [CannedResponse.bad_gateway()]
    api_server.responses[str(USER)] = CannedResponse(body=body)

    assert quick_client.get(path=USER.target) == body
    assert len(api_server.requests) == 2


def test_a_page_answered_with_a_server_error_is_asked_again(api_server, quick_client):
    """
    A page answered with a server error is asked again.
    """
    page = [{"number": 1}]
    first_page = LISTING.page(number=1)
    api_server.queued_responses[str(first_page)] = [CannedResponse.bad_gateway()]
    api_server.responses[str(first_page)] = CannedResponse(body=page)

    assert quick_client.get_pages(path=LISTING.target) == [page]


def test_a_read_that_keeps_failing_is_asked_again_only_as_often_as_the_policy_allows(
    api_server, quick_client
):
    """
    A read that keeps failing is asked again only as often as the policy allows.
    """
    api_server.responses[str(USER)] = CannedResponse.bad_gateway()

    with pytest.raises(GitHubRequestFailed) as refused:
        quick_client.get(path=USER.target)

    assert refused.value.status == HTTPStatus.BAD_GATEWAY
    assert len(api_server.requests) == 1 + quick_client.retry_policy.retries


def test_a_read_whose_answer_is_cut_short_is_asked_again(api_server, quick_client):
    """
    A connection that drops in the middle of the answer is as passing as one that drops
    before it.
    """
    body = {"login": "a-login"}
    api_server.queued_responses[str(USER)] = [
        CannedResponse(body=body, withheld_length=1)
    ]
    api_server.responses[str(USER)] = CannedResponse(body=body)

    assert quick_client.get(path=USER.target) == body
    assert len(api_server.requests) == 2


def test_an_answer_that_keeps_being_cut_short_is_no_answer(api_server, quick_client):
    """
    A caller told GitHub was not read never takes the part that arrived for the whole.
    """
    api_server.responses[str(USER)] = CannedResponse(
        body={"login": "a-login"}, withheld_length=1
    )

    response = quick_client.attempt_get(path=USER.target)

    assert type(response.failure) is GitHubUnreachableError


def test_a_path_no_request_can_carry_is_no_network_problem(api_server, quick_client):
    """
    Asking again cannot help, so the mistake reaches the caller as what it is.
    """
    with pytest.raises(InvalidURL):
        quick_client.attempt_get(path="repos/owner/a name with spaces")

    assert api_server.requests == []


def test_a_read_asked_again_reports_each_wait(api_server, quick_client):
    """
    A read that kept failing reports the wait before each time it was asked again.
    """
    api_server.responses[str(USER)] = CannedResponse.bad_gateway()

    response = quick_client.attempt_get(path=USER.target)

    assert response.waits == tuple(quick_client.retry_policy.delays())


def test_a_read_asked_again_waits_as_long_as_the_policy_says(
    api_server, monkeypatch: pytest.MonkeyPatch
):
    """
    Each wait is made, not only reported.
    """
    api_server.responses[str(USER)] = CannedResponse.bad_gateway()
    client = GitHubRestClient(token=TOKEN, api_root=api_server.root)
    waited: list[float] = []
    monkeypatch.setattr(time, "sleep", waited.append)

    client.attempt_get(path=USER.target)

    assert waited == [delay.total_seconds() for delay in client.retry_policy.delays()]


def test_a_read_answered_at_once_reports_no_wait(api_server, quick_client):
    """
    A read GitHub answered the first time waited for nothing.
    """
    api_server.responses[str(USER)] = CannedResponse(body={"login": "someone"})

    assert quick_client.attempt_get(path=USER.target).waits == ()


def test_a_refusal_that_is_not_a_server_error_is_not_asked_again(
    api_server, quick_client
):
    """
    A refusal that is not a server error is not asked again.
    """
    with pytest.raises(GitHubRequestFailed):
        quick_client.get(path=MISSING_PULL_REQUEST_PATH)

    assert len(api_server.requests) == 1


def test_a_write_answered_with_a_server_error_is_not_sent_again(
    api_server, quick_client
):
    """
    A write answered with a server error is not sent again.
    """
    api_server.responses[str(COMMENTS)] = CannedResponse.bad_gateway()

    response = quick_client.attempt_send(write=COMMENT)

    assert response.failure.status == HTTPStatus.BAD_GATEWAY
    assert len(api_server.requests) == 1


# %% asking again after no answer


@dataclass(frozen=True, kw_only=True)
class ConnectionDroppingClient(GitHubRestClient):
    """
    A client whose first calls get no answer, as when the connection drops, and whose
    later ones reach the server.
    """

    unanswered_call_count: int = 1
    """
    How many calls, counted from the first, get no answer.
    """

    calls: list[str] = field(default_factory=list)
    """
    The path of every call made, oldest first.
    """

    def _exchange(
        self,
        *,
        method: HttpMethod,
        path: str,
        payload: Mapping[str, Any] | None,
        conditional_headers: Mapping[str, str],
    ) -> GitHubResponse:
        self.calls.append(path)
        if len(self.calls) <= self.unanswered_call_count:
            return GitHubResponse(
                body=None,
                failure=GitHubUnreachableError(
                    method=method, path=path, reason="the connection was dropped"
                ),
            )
        return super()._exchange(
            method=method,
            path=path,
            payload=payload,
            conditional_headers=conditional_headers,
        )


def dropping_client(
    api_server: RecordingApiServer, unanswered_call_count: int
) -> ConnectionDroppingClient:
    """
    :param api_server: The server the calls reach once answered.
    :param unanswered_call_count: How many calls get no answer first.
    :return: A client that asks again without waiting between the attempts.
    """
    return ConnectionDroppingClient(
        token=TOKEN,
        api_root=api_server.root,
        retry_policy=RetryPolicy(first_delay=timedelta(0)),
        unanswered_call_count=unanswered_call_count,
    )


def test_a_read_that_gets_no_answer_is_asked_again(api_server):
    """
    A read that gets no answer is asked again.
    """
    body = {"login": "someone"}
    api_server.responses[str(USER)] = CannedResponse(body=body)
    client = dropping_client(api_server, unanswered_call_count=1)

    assert client.get(path=USER.target) == body
    assert len(client.calls) == 2


def test_a_page_that_gets_no_answer_is_asked_again(api_server):
    """
    A page that gets no answer is asked again.
    """
    page = [{"number": 1}]
    api_server.responses[str(LISTING.page(number=1))] = CannedResponse(body=page)

    assert dropping_client(api_server, unanswered_call_count=1).get_pages(
        path=LISTING.target
    ) == [page]


def test_a_read_that_never_gets_an_answer_is_asked_again_only_as_often_as_allowed(
    api_server,
):
    """
    A read that never gets an answer is asked again only as often as allowed.
    """
    client = dropping_client(api_server, unanswered_call_count=100)

    with pytest.raises(GitHubUnreachableError):
        client.get(path=USER.target)

    assert len(client.calls) == 1 + client.retry_policy.retries


def test_a_write_that_gets_no_answer_is_not_sent_again(api_server):
    """
    A write that gets no answer is not sent again.
    """
    client = dropping_client(api_server, unanswered_call_count=1)

    response = client.attempt_send(write=COMMENT)

    assert type(response.failure) is GitHubUnreachableError
    assert len(client.calls) == 1


def test_the_wait_between_attempts_grows_by_the_policys_factor():
    """
    The wait between attempts grows by the policys factor.
    """
    policy = RetryPolicy(retries=3, first_delay=timedelta(seconds=1), delay_factor=2.0)

    assert policy.delays() == [
        timedelta(seconds=1),
        timedelta(seconds=2),
        timedelta(seconds=4),
    ]


# %% waiting where GitHub asks to


def secondary_limit_response(seconds: int) -> CannedResponse:
    """
    :param seconds: How long GitHub asks to wait.
    :return: Its answer to too many calls in a short time.
    """
    return CannedResponse.rate_limited(
        message="You have exceeded a secondary rate limit.",
        headers={ResponseHeader.RETRY_AFTER: str(seconds)},
    )


def test_a_read_github_asks_to_repeat_soon_is_asked_again(api_server):
    """
    A policy that allows such a wait asks again once it is over.
    """
    body = {"login": "someone"}
    api_server.queued_responses[str(USER)] = [secondary_limit_response(seconds=0)]
    api_server.responses[str(USER)] = CannedResponse(body=body)
    client = GitHubRestClient(
        token=TOKEN,
        api_root=api_server.root,
        retry_policy=RetryPolicy(longest_rate_limit_wait=timedelta(minutes=1)),
    )

    assert client.get(path=USER.target) == body
    assert len(api_server.requests) == 2


@pytest.mark.parametrize(
    "policy",
    [RetryPolicy(), RetryPolicy(longest_rate_limit_wait=timedelta(minutes=1))],
    ids=["allows-no-wait", "allows-a-shorter-wait"],
)
def test_a_read_github_asks_to_repeat_later_fails(api_server, policy):
    """
    A wait longer than the policy allows is not waited.
    """
    api_server.responses[str(USER)] = secondary_limit_response(seconds=3600)
    client = GitHubRestClient(
        token=TOKEN, api_root=api_server.root, retry_policy=policy
    )

    with pytest.raises(GitHubRateLimitReached):
        client.get(path=USER.target)

    assert len(api_server.requests) == 1


# %% the pace of many reads


@dataclass(kw_only=True)
class TimePassedBySleeping:
    """
    A clock that only a sleep moves.
    """

    seconds: float = 0.0
    """
    What it shows.
    """

    def tell(self) -> float:
        """
        :return: The seconds since it began.
        """
        return self.seconds

    def sleep(self, seconds: float) -> None:
        """
        :param seconds: How long to sleep.
        """
        self.seconds += seconds


def test_requests_past_the_most_a_minute_wait_for_the_minute_to_pass():
    """
    Two a minute are sent at once, and each later one a minute after the one two before.
    """
    clock = TimePassedBySleeping()
    pace = RequestPace(requests_per_minute=2, clock=clock.tell, sleep=clock.sleep)
    sent_at = []

    for _ in range(5):
        pace.wait_for_turn()
        sent_at.append(clock.seconds)

    assert sent_at == [0, 0, 60, 60, 120]


def test_every_page_of_a_listing_waits_for_its_turn(api_server):
    """
    A client given a pace keeps it with each request it sends.
    """
    api_server.responses[str(LISTING.page(number=1))] = CannedResponse(
        body=[], next_page_link=True
    )
    api_server.responses[str(LISTING.page(number=2))] = CannedResponse(body=[])
    clock = TimePassedBySleeping()
    client = GitHubRestClient(
        token=TOKEN,
        api_root=api_server.root,
        pace=RequestPace(requests_per_minute=1, clock=clock.tell, sleep=clock.sleep),
    )

    client.get_pages(path=LISTING.target)

    assert clock.seconds == 60


# %% refusals


def test_a_refused_call_raises_with_its_status_and_request_line(api_server, client):
    """
    A refused call raises with its status and request line.
    """
    with pytest.raises(GitHubRequestFailed) as refused:
        client.get(path=MISSING_PULL_REQUEST_PATH)

    assert (refused.value.status, refused.value.method, refused.value.path) == (
        HTTPStatus.NOT_FOUND,
        HttpMethod.GET,
        MISSING_PULL_REQUEST_PATH,
    )


def test_an_attempt_at_a_missing_resource_reads_as_not_found(api_server, client):
    """
    A 404 answer reads as not found.
    """
    assert client.attempt_get(path=MISSING_PULL_REQUEST_PATH).is_not_found


@pytest.mark.parametrize(
    "status", [HTTPStatus.FORBIDDEN, HTTPStatus.INTERNAL_SERVER_ERROR]
)
def test_an_attempt_refused_otherwise_does_not_read_as_not_found(
    api_server, quick_client, status
):
    """
    A refusal other than 404 says nothing about whether the resource exists.
    """
    api_server.responses[f"GET /{REPOSITORY.api_path}"] = CannedResponse(
        body=None, status=status
    )

    assert not quick_client.attempt_get(path=REPOSITORY.api_path).is_not_found


def test_a_rejected_credential_is_its_own_failure(api_server, client):
    """
    A 401 is a :class:`GitHubCredentialRejected`, not only a refused call.
    """
    api_server.responses["GET /user"] = CannedResponse(
        body=None, status=HTTPStatus.UNAUTHORIZED
    )

    with pytest.raises(GitHubCredentialRejected):
        client.get(path="/user")


def limit_reached(
    api_server: RecordingApiServer, answer: CannedResponse
) -> GitHubRequestFailed:
    """
    :param api_server: The stand-in that refuses the read.
    :param answer: What it refuses the read with.
    :return: The failure of the read.
    """
    api_server.responses[str(USER)] = answer
    client = GitHubRestClient(token=TOKEN, api_root=api_server.root)
    return client.attempt_get(path=USER.target).failure


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (HTTPStatus.FORBIDDEN, "API rate limit exceeded for user ID 1."),
        (HTTPStatus.FORBIDDEN, "You have exceeded a secondary rate limit."),
        (HTTPStatus.TOO_MANY_REQUESTS, "Too many requests."),
    ],
)
def test_a_call_over_the_rate_limit_is_its_own_failure(
    api_server, status: HTTPStatus, message: str
):
    """
    GitHub tells it from a missing permission by its message alone, or by the status.
    """
    failure = limit_reached(
        api_server,
        CannedResponse.rate_limited(status=status, message=message, headers={}),
    )

    assert type(failure) is GitHubRateLimitReached
    assert failure.retry_time is None


def test_a_missing_permission_is_not_the_rate_limit(api_server):
    """
    The last call the limit allows can be refused for another reason.
    """
    failure = limit_reached(
        api_server,
        CannedResponse.rate_limited(
            message="Resource not accessible by personal access token",
            headers={ResponseHeader.REMAINING_CALLS: "0"},
        ),
    )

    assert type(failure) is GitHubRequestFailed


def test_a_used_up_limit_says_when_it_is_renewed(api_server):
    """
    The time is the one the answer's header gives.
    """
    renewal = datetime(2027, 1, 1, 12, 30, tzinfo=UTC)

    failure = limit_reached(
        api_server,
        CannedResponse.rate_limited(
            headers={
                ResponseHeader.REMAINING_CALLS: "0",
                ResponseHeader.LIMIT_RENEWAL: str(int(renewal.timestamp())),
            }
        ),
    )

    assert failure.retry_time == renewal


@pytest.mark.parametrize(
    "headers",
    [
        {
            ResponseHeader.REMAINING_CALLS: "7",
            ResponseHeader.LIMIT_RENEWAL: str(
                int(datetime(2027, 1, 1, tzinfo=UTC).timestamp())
            ),
        },
        {ResponseHeader.REMAINING_CALLS: "0", ResponseHeader.LIMIT_RENEWAL: "9" * 14},
        {ResponseHeader.RETRY_AFTER: "9" * 20},
    ],
    ids=["limit not used up", "renewal beyond any date", "wait beyond any date"],
)
def test_a_refusal_naming_no_time_to_call_again_says_none(
    api_server, headers: dict[ResponseHeader, str]
):
    """
    A limit that is not used up is not what refused the call, and a number too large
    gives no time.
    """
    failure = limit_reached(api_server, CannedResponse.rate_limited(headers=headers))

    assert failure.retry_time is None


def test_a_wait_asked_for_is_counted_from_the_answer(api_server):
    """
    ``Retry-After`` goes before the renewal of a limit that is not used up.
    """
    wait = timedelta(seconds=90)
    asked = datetime.now(UTC)

    failure = limit_reached(
        api_server,
        CannedResponse.rate_limited(
            headers={ResponseHeader.RETRY_AFTER: str(int(wait.total_seconds()))}
        ),
    )

    assert asked + wait <= failure.retry_time <= datetime.now(UTC) + wait


def test_a_read_of_a_moved_repository_raises_that_it_moved(api_server, client):
    """
    A read of a moved repository raises that it moved.
    """
    api_server.responses[str(LISTING)] = MOVED

    with pytest.raises(GitHubRepositoryMoved):
        client.get(path=LISTING.target)


def test_a_listing_of_a_moved_repository_raises_that_it_moved(api_server, client):
    """
    A listing of a moved repository raises that it moved.
    """
    api_server.responses[str(LISTING.page(number=1))] = MOVED

    with pytest.raises(GitHubRepositoryMoved):
        client.get_pages(path=LISTING.target)


def test_a_refusal_names_a_given_credential(client):
    """
    A refusal of a client given its token says the request used that token.
    """
    response = client.attempt_get(path=MISSING_PULL_REQUEST_PATH)

    assert response.failure.credential_origin is CredentialProvider.CALLER


def test_a_refusal_names_the_variable_the_credential_came_from(
    monkeypatch, no_token_variables, api_server
):
    """
    A refusal says which variable held the token the request used.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, TOKEN)
    client = GitHubRestClient(api_root=api_server.root)

    response = client.attempt_get(path=MISSING_PULL_REQUEST_PATH)

    assert response.failure.credential_origin is GitHubCredentialVariable.GH_TOKEN


@pytest.mark.parametrize(
    "origin",
    [*GitHubCredentialVariable, *CredentialProvider],
)
def test_every_place_a_token_comes_from_is_a_credential_origin(origin):
    """
    Variables and the other providers are all origins a refusal can name.
    """
    assert isinstance(origin, CredentialOrigin)


def test_a_rejected_token_from_a_variable_suggests_setting_that_variable(
    monkeypatch, no_token_variables, api_server
):
    """
    A rejected token read from a variable is renewed by setting that variable.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, TOKEN)
    api_server.responses["GET /user"] = CannedResponse(
        body=None, status=HTTPStatus.UNAUTHORIZED
    )

    response = GitHubRestClient(api_root=api_server.root).attempt_get(path="/user")

    assert GitHubCredentialVariable.GH_TOKEN in response.failure.suggest_correction()


# %% the credential


def test_a_write_that_gets_no_answer_carries_why_instead_of_raising():
    """
    A write that gets no answer carries why instead of raising.
    """
    with RecordingApiServer().serving() as stopped_server:
        root = stopped_server.root
    client = GitHubRestClient(token=TOKEN, api_root=root)

    response = client.attempt_send(write=COMMENT)

    assert type(response.failure) is GitHubUnreachableError
    assert (response.failure.method, response.failure.path) == (
        COMMENT.method,
        COMMENT.path,
    )


def test_a_read_that_gets_no_answer_raises():
    """
    A read that gets no answer raises.
    """
    with RecordingApiServer().serving() as stopped_server:
        root = stopped_server.root

    with pytest.raises(GitHubUnreachableError):
        GitHubRestClient(token=TOKEN, api_root=root).get(path="/user")


@pytest.fixture
def no_token_variables(monkeypatch):
    """
    Unset every variable a GitHub token is read from.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.delenv(variable, raising=False)


def test_the_credential_comes_from_the_first_token_variable_set(
    monkeypatch, no_token_variables
):
    """
    The credential is the first token variable set, and names that variable.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GITHUB_TOKEN, TOKEN)

    assert GitHubRestClient().credential == GitHubCredential(
        token=TOKEN, origin=GitHubCredentialVariable.GITHUB_TOKEN
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_with_no_token_variable_the_credential_comes_from_gh(
    monkeypatch, no_token_variables, stub_bin
):
    """
    Without a token variable, the credential is gh's login.
    """
    stub_bin.install(executable_name=GitHubExecutable.COMMAND_LINE)
    monkeypatch.setenv(SearchPathVariable.EXECUTABLE_SEARCH_PATH, str(stub_bin.path))
    monkeypatch.setenv(StubEnvironmentVariable.AUTH_TOKEN, TOKEN)

    assert GitHubRestClient().credential == GitHubCredential(
        token=TOKEN, origin=CredentialProvider.GH_LOGIN
    )


def test_with_no_token_variable_and_gh_logged_out_there_is_no_credential(
    monkeypatch, no_token_variables, stub_bin
):
    """
    With no token variable and gh logged out there is no credential.
    """
    stub_bin.install(executable_name=GitHubExecutable.COMMAND_LINE)
    monkeypatch.setenv(SearchPathVariable.EXECUTABLE_SEARCH_PATH, str(stub_bin.path))
    monkeypatch.delenv(StubEnvironmentVariable.AUTH_TOKEN, raising=False)

    with pytest.raises(GitHubCredentialUnavailableError):
        GitHubRestClient().credential


def test_with_no_token_variable_and_no_gh_there_is_no_credential(
    monkeypatch, no_token_variables, tmp_path
):
    """
    With no token variable and no gh there is no credential.
    """
    monkeypatch.setenv(SearchPathVariable.EXECUTABLE_SEARCH_PATH, str(tmp_path))

    with pytest.raises(GitHubCredentialUnavailableError):
        GitHubRestClient().credential


def test_a_client_is_built_with_no_credential_and_asks_for_one_at_its_first_request(
    monkeypatch, no_token_variables, tmp_path, api_server
):
    """
    A client is built with no credential and asks for one at its first request.
    """
    monkeypatch.setenv(SearchPathVariable.EXECUTABLE_SEARCH_PATH, str(tmp_path))
    client = GitHubRestClient(api_root=api_server.root)

    with pytest.raises(GitHubCredentialUnavailableError):
        client.get(path="/user")
    assert api_server.requests == []


# %% calls that need no token


def test_an_unauthenticated_call_sends_no_token_even_with_one_in_the_environment(
    monkeypatch, no_token_variables, api_server
):
    """
    A token in the environment is never read into an unauthenticated call.
    """
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, TOKEN)
    api_server.responses[str(COMMENTS)] = CannedResponse(
        body={}, status=HTTPStatus.CREATED
    )

    UnauthenticatedGitHubRestClient(api_root=api_server.root).send(write=COMMENT)

    assert api_server.requests == [
        ReceivedRequest(
            method=COMMENTS.method,
            target=COMMENTS.target,
            authorization=None,
            body=COMMENT.to_json(),
        )
    ]


def test_a_refusal_of_an_unauthenticated_call_says_it_sent_no_token(api_server):
    """
    A refusal of an unauthenticated call names no token as what it used.
    """
    response = UnauthenticatedGitHubRestClient(api_root=api_server.root).attempt_get(
        path=MISSING_PULL_REQUEST_PATH
    )

    assert response.failure.credential_origin is CredentialProvider.NO_TOKEN


# %% a request that gets no answer in time


def test_a_read_that_hangs_ends_at_the_timeout():
    """
    A read that hangs ends at the timeout.
    """
    with silent_server() as port:
        client = GitHubRestClient(
            token=TOKEN,
            api_root=f"http://127.0.0.1:{port}",
            request_timeout=timedelta(seconds=0.2),
        )

        with pytest.raises(GitHubRequestTimedOut):
            client.get(path=USER.target)


def test_a_read_that_times_out_is_not_asked_again():
    """
    A read that times out is not asked again.
    """
    with silent_server() as port:
        client = GitHubRestClient(
            token=TOKEN,
            api_root=f"http://127.0.0.1:{port}",
            request_timeout=timedelta(seconds=0.2),
        )

        response = client.attempt_get(path=USER.target)

    assert type(response.failure) is GitHubRequestTimedOut
    assert response.waits == ()


def test_a_read_that_times_out_is_asked_again_where_its_policy_says_so():
    """
    One slow answer is no reason to throw away the thousands a long run read already.
    """
    with silent_server() as port:
        client = GitHubRestClient(
            token=TOKEN,
            api_root=f"http://127.0.0.1:{port}",
            request_timeout=timedelta(seconds=0.2),
            retry_policy=RetryPolicy(
                first_delay=timedelta(), asks_again_after_timeout=True
            ),
        )

        response = client.attempt_get(path=USER.target)

    assert type(response.failure) is GitHubRequestTimedOut
    assert response.waits == (timedelta(),) * RetryPolicy().retries


def test_a_request_has_the_network_timeout_unless_told_otherwise():
    """
    A request has the network timeout unless told otherwise.
    """
    assert GitHubRestClient(token=TOKEN).request_timeout == NETWORK_TIMEOUT
