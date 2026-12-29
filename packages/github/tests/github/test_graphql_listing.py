"""
Tests for reading a paged GraphQL listing to its last page.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.graphql import GraphQLRequest
from basstler.github.graphql_listing import AttemptedGraphQLRequest, GraphQLListing
from basstler.github.review_models import PageInfo

# %% a listing of two connections


@dataclass(frozen=True, kw_only=True)
class TwoConnectionPage:
    """
    One page of a query that pages two connections at once.
    """

    first: PageInfo
    """
    Where the first connection's page stands.
    """

    second: PageInfo
    """
    Where the second connection's page stands.
    """


def page_info(has_next_page: bool, end_cursor: str | None) -> dict[str, Any]:
    """
    :return: A ``pageInfo`` as GitHub answers it.
    """
    return {"hasNextPage": has_next_page, "endCursor": end_cursor}


@dataclass(kw_only=True)
class RecordedAnswers:
    """
    Answers each request with the next recorded result, keeping every request.
    """

    results: list[AttemptedGraphQLRequest]
    """
    The results, first first.
    """

    requests: list[GraphQLRequest] = field(default_factory=list)
    """
    Every request sent.
    """

    def attempt(self, *, request: GraphQLRequest) -> AttemptedGraphQLRequest:
        """
        :return: The next recorded result.
        """
        self.requests.append(request)
        return self.results.pop(0)


LISTING = GraphQLListing(
    query="query",
    read_page=lambda result: TwoConnectionPage(
        first=PageInfo.from_json(data=result["first"]),
        second=PageInfo.from_json(data=result["second"]),
    ),
    connections={
        "first_cursor": lambda page: page.first,
        "second_cursor": lambda page: page.second,
    },
    variables={"owner": "owner"},
)
"""
A listing whose pages each hold one page of two connections.
"""


def test_each_page_is_asked_for_by_every_connections_cursor_until_none_has_more():
    """
    The listing goes on while any connection has a next page, asking for it by every
    connection's cursor, and the first request names no cursor.
    """
    answers = RecordedAnswers(
        results=[
            AttemptedGraphQLRequest(
                result={"first": page_info(True, "a"), "second": page_info(False, "b")}
            ),
            AttemptedGraphQLRequest(
                result={"first": page_info(False, "c"), "second": page_info(False, "b")}
            ),
        ]
    )

    pages = LISTING.attempt_pages(
        attempt=lambda request: answers.attempt(request=request)
    ).pages

    assert len(pages) == 2
    assert [request.variables for request in answers.requests] == [
        {"owner": "owner", "first_cursor": None, "second_cursor": None},
        {"owner": "owner", "first_cursor": "a", "second_cursor": "b"},
    ]


def test_a_connection_read_to_its_end_is_not_read_again_from_its_start():
    """
    A connection past its end answers an empty page without a cursor, and is still asked
    for by its last one while the other connection goes on.
    """
    answers = RecordedAnswers(
        results=[
            AttemptedGraphQLRequest(
                result={"first": page_info(True, "a"), "second": page_info(False, "b")}
            ),
            AttemptedGraphQLRequest(
                result={"first": page_info(True, "c"), "second": page_info(False, None)}
            ),
            AttemptedGraphQLRequest(
                result={
                    "first": page_info(False, "d"),
                    "second": page_info(False, None),
                }
            ),
        ]
    )

    LISTING.attempt_pages(attempt=lambda request: answers.attempt(request=request))

    assert [request.variables for request in answers.requests] == [
        {"owner": "owner", "first_cursor": None, "second_cursor": None},
        {"owner": "owner", "first_cursor": "a", "second_cursor": "b"},
        {"owner": "owner", "first_cursor": "c", "second_cursor": "b"},
    ]


def test_a_refused_page_ends_the_listing_with_the_pages_read_before_it():
    """
    A refusal keeps the pages already read and says what GitHub refused with.
    """
    answers = RecordedAnswers(
        results=[
            AttemptedGraphQLRequest(
                result={"first": page_info(True, "a"), "second": page_info(False, None)}
            ),
            AttemptedGraphQLRequest(refusals=("forbidden",)),
        ]
    )

    attempt = LISTING.attempt_pages(
        attempt=lambda request: answers.attempt(request=request)
    )

    assert (len(attempt.pages), attempt.refusals) == (1, ("forbidden",))


def test_a_page_that_cannot_be_read_ends_the_listing_with_a_refusal():
    """
    The page read before it is kept, as before a page GitHub refuses.
    """
    listing = GraphQLListing(
        query="query",
        read_page=lambda result: PageInfo.from_json_if_valid(data=result),
        connections={"cursor": lambda page: page},
    )
    answers = RecordedAnswers(
        results=[
            AttemptedGraphQLRequest(result=page_info(True, "a")),
            AttemptedGraphQLRequest(result={}),
        ]
    )

    attempt = listing.attempt_pages(
        attempt=lambda request: answers.attempt(request=request)
    )

    assert (len(attempt.pages), len(attempt.refusals)) == (1, 1)


def test_a_next_page_without_a_cursor_of_its_own_ends_the_listing_with_a_refusal():
    """
    Asking for it would answer the same page for ever.
    """
    endless = {"first": page_info(True, None), "second": page_info(False, None)}
    answers = RecordedAnswers(results=[AttemptedGraphQLRequest(result=endless)])

    attempt = LISTING.attempt_pages(
        attempt=lambda request: answers.attempt(request=request)
    )

    assert (len(attempt.pages), len(attempt.refusals)) == (1, 1)


def test_every_page_is_refused_when_one_cannot_be_asked_for():
    """
    Part of a listing is never passed off as all of it.
    """
    endless = {"first": page_info(True, None), "second": page_info(False, None)}

    with pytest.raises(GraphQLErrorsReturned):
        LISTING.pages(execute=lambda request: endless)
