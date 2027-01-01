"""
A GraphQL query that lists something one page at a time, read to its last page.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from basstler.github.client import GitHubResponse, GitHubWriter
from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.graphql import GraphQLRequest, GraphQLResponse
from basstler.github.review_models import PageInfo

# %% one request's outcome


@dataclass(frozen=True, kw_only=True)
class AttemptedGraphQLRequest:
    """
    GitHub's answer to a GraphQL request, or what it refused the request with.
    """

    result: Any = None
    """
    What the request returned, ``None`` when it was refused.
    """

    refusals: tuple[str, ...] = ()
    """
    What GitHub refused the request with, empty when it answered.
    """

    @classmethod
    def send(
        cls, *, github: GitHubWriter, request: GraphQLRequest
    ) -> AttemptedGraphQLRequest:
        """
        :param github: What sends the request.
        :param request: The request to send.
        :return: Its result, or what GitHub refused it with.
        """
        return cls.from_response(response=github.attempt_send(write=request))

    @classmethod
    def from_response(cls, *, response: GitHubResponse) -> AttemptedGraphQLRequest:
        """
        :param response: GitHub's answer to a GraphQL request.
        :return: The request's result, or what GitHub refused it with.
        """
        if response.failure is not None:
            return cls(refusals=(response.failure.error_message(),))
        answer = GraphQLResponse.from_json_if_valid(data=response.body)
        if answer is None:
            return cls(refusals=("GitHub's answer is no answer to a GraphQL request",))
        if answer.errors:
            return cls(refusals=tuple(error.message for error in answer.errors))
        return cls(result=answer.data or {})


# %% the listing


@dataclass(frozen=True, kw_only=True)
class ListingAttempt[Page]:
    """
    The pages a listing read, up to the first one GitHub refused or that cannot be read.
    """

    pages: tuple[Page, ...]
    """
    The pages read, first page first.
    """

    refusals: tuple[str, ...] = ()
    """
    Why the next page was not read, empty when every page was.
    """


@dataclass(frozen=True, kw_only=True)
class GraphQLListing[Page]:
    """
    A query reading one page of each of its connections at a time, each asked for by a
    cursor variable of its own.
    """

    query: str
    """
    The GraphQL document.
    """

    read_page: Callable[[dict[str, Any]], Page | None]
    """
    Reads the page out of what the query answers, ``None`` when that holds no page.
    """

    connections: Mapping[str, Callable[[Page], PageInfo]]
    """
    Each cursor variable, with how to read where its connection's page stands.
    """

    variables: Mapping[str, Any] = field(default_factory=dict)
    """
    The query's variables other than the cursors.
    """

    def pages(
        self, *, execute: Callable[[GraphQLRequest], dict[str, Any]]
    ) -> tuple[Page, ...]:
        """
        :param execute: Sends a request and returns its result, raising if refused.
        :raises GraphQLErrorsReturned: If a page cannot be read or asked for.
        :return: Every page, first page first.
        """
        listing = self.attempt_pages(
            attempt=lambda request: AttemptedGraphQLRequest(result=execute(request))
        )
        if listing.refusals:
            raise GraphQLErrorsReturned(messages=listing.refusals)
        return listing.pages

    def attempt_pages(
        self, *, attempt: Callable[[GraphQLRequest], AttemptedGraphQLRequest]
    ) -> ListingAttempt[Page]:
        """
        :param attempt: Sends a request and returns its result or its refusals.
        :return: Every page up to the first refusal, unreadable page or next page
            without a cursor of its own, and that reason.
        """
        pages: list[Page] = []
        asked_for: Mapping[str, str | None] | None = None
        cursors: Mapping[str, str | None] | None = dict.fromkeys(self.connections)
        while cursors is not None:
            if cursors == asked_for:
                return ListingAttempt(
                    pages=tuple(pages), refusals=("the next page has no cursor",)
                )
            attempted = attempt(
                GraphQLRequest(self.query, {**self.variables, **cursors})
            )
            if attempted.refusals:
                return ListingAttempt(pages=tuple(pages), refusals=attempted.refusals)
            page = self.read_page(attempted.result)
            if page is None:
                return ListingAttempt(
                    pages=tuple(pages), refusals=("GitHub's answer holds no page",)
                )
            pages.append(page)
            asked_for = cursors
            cursors = self.next_cursors(page=page, cursors=cursors)
        return ListingAttempt(pages=tuple(pages))

    def next_cursors(
        self, *, page: Page, cursors: Mapping[str, str | None]
    ) -> dict[str, str | None] | None:
        """
        :param page: The page last read.
        :param cursors: The cursors it was asked for by, kept for a connection already
            read to its end, whose empty page has no cursor of its own.
        :return: The cursors asking for the page after *page*, ``None`` when no
            connection has one.
        """
        positions = {
            variable: read(page) for variable, read in self.connections.items()
        }
        if not any(position.has_next_page for position in positions.values()):
            return None
        return {
            variable: position.end_cursor or cursors[variable]
            for variable, position in positions.items()
        }
