"""
The recorded upstream pull request the REST reader tests read, and a reader over it.
"""

from __future__ import annotations

from enum import StrEnum

from basstler.github.pull_request_models import UpstreamPullRequestSnapshot
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.rest_models import RestPullRequestSummary
from basstler.upstream_reviews.readers import (
    RestPullRequestReader,
    UpstreamPullRequestReader,
    UpstreamRestRoute,
)

from basstler_testing.upstream_reviews.replay import (
    RecordedResponse,
    RecordedRestResponse,
    ReplayingClient,
    ReplayingRestClient,
)

# %% the recorded pull request


class Example(StrEnum):
    """
    The identities the recorded responses were built around.
    """

    UPSTREAM_OWNER = "example-upstream"
    UPSTREAM_NAME = "example-repo"
    FORK_OWNER = "example-fork-owner"
    BRANCH = "some-branch"


UPSTREAM = Repository(owner=Example.UPSTREAM_OWNER, name=Example.UPSTREAM_NAME)
ROUTE = UpstreamRestRoute(repository=UPSTREAM)
NUMBER = 513
PULL_REQUEST = PullRequestReference(repository=UPSTREAM, number=NUMBER)
HEAD_SHA = RestPullRequestSummary.from_json(
    data=RecordedRestResponse.PULL_REQUEST.load()
).head.commit


def pull_request_responses(
    check_runs: RecordedRestResponse = RecordedRestResponse.CHECK_RUNS,
    status: RecordedRestResponse = RecordedRestResponse.STATUS,
) -> dict[str, object]:
    """
    Every response reading the recorded pull request takes, keyed by the path it
    answers.

    :param check_runs: The check runs the head commit carries.
    :param status: The commit statuses it carries.
    :return: The responses.
    """
    return {
        ROUTE.pull_request(number=NUMBER): RecordedRestResponse.PULL_REQUEST.load(),
        ROUTE.reviews(number=NUMBER): RecordedRestResponse.REVIEWS.load(),
        ROUTE.review_comments(
            number=NUMBER
        ): RecordedRestResponse.REVIEW_COMMENTS.load(),
        ROUTE.review_threads(number=NUMBER): RecordedRestResponse.REVIEW_THREADS.load(),
        ROUTE.check_runs(commit=HEAD_SHA): check_runs.load(),
        ROUTE.commit_status(commit=HEAD_SHA): status.load(),
    }


def make_reader(responses: dict[str, object]) -> RestPullRequestReader:
    """
    :param responses: What each path answers with.
    :return: A REST reader over them, for the recorded upstream and fork.
    """
    return RestPullRequestReader(
        client=ReplayingRestClient(responses=responses),
        upstream_repository=UPSTREAM,
        fork_owner=Example.FORK_OWNER,
    )


def graphql_reader() -> UpstreamPullRequestReader:
    """
    :return: A GraphQL reader answering from the recorded pages, for the recorded
        upstream and fork.
    """
    return UpstreamPullRequestReader(
        client=ReplayingClient(
            responses=[
                RecordedResponse.PULL_REQUEST_PAGE_ONE.load(),
                RecordedResponse.PULL_REQUEST_PAGE_TWO.load(),
            ]
        ),
        upstream_repository=UPSTREAM,
        fork_owner=Example.FORK_OWNER,
    )


def read_over_graphql() -> UpstreamPullRequestSnapshot:
    """
    :return: The recorded pull request, as the GraphQL reader reads its recorded pages.
    """
    return graphql_reader().read_current_state(pull_request_number=NUMBER)
