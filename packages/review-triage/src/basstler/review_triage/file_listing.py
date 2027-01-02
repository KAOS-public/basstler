"""
The files GitHub lists in a pull request, with whether the account asking has viewed
each.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import Field

from basstler.git.commit import GitCommit
from basstler.github.client import GitHubWriter, RetryPolicy
from basstler.github.graphql import GraphQLRequest
from basstler.github.graphql_listing import AttemptedGraphQLRequest, GraphQLListing
from basstler.github.pull_request_changes import RestPullRequest
from basstler.github.review_models import Author, PageInfo
from basstler.github.wire_form import CommitObjectHash
from basstler.json_model import ValidatedJSONModel
from basstler.review_triage.exceptions import PullRequestHeadMoved
from basstler.review_triage.locations import ReviewTriageLocation
from basstler.text_file import TextFile

# %% the payloads


class ViewedFilesVariable(StrEnum):
    """
    The variables of the mutation marking files of a pull request viewed.
    """

    PULL_REQUEST = "pullRequestId"
    """
    What GitHub's GraphQL API identifies the pull request by.
    """

    PATH_PREFIX = "file"
    """
    What the variable holding each file's path, and the mutation marking it, is named
    by, followed by the file's position in the request.
    """


class PullRequestVariables(ValidatedJSONModel):
    """
    The variables of a GraphQL document about one pull request.
    """

    pull_request_node_identifier: Annotated[
        str, Field(alias=ViewedFilesVariable.PULL_REQUEST)
    ]
    """
    What GitHub's GraphQL API identifies the pull request by.
    """


class FilesPageVariable(StrEnum):
    """
    The paging variables of the query reading one page of a pull request's files.
    """

    CURSOR = "after"
    """
    The cursor of the page before, ``None`` for the first page.
    """


class FilesPageRequest(PullRequestVariables):
    """
    The variables of the query reading one page of a pull request's files.
    """

    cursor: Annotated[str | None, Field(alias=FilesPageVariable.CURSOR)] = None
    """
    The cursor of the page before, ``None`` for the first page.
    """


class FileViewedState(StrEnum):
    """
    Whether an account has viewed a file of a pull request, as GitHub keeps it.
    """

    VIEWED = "VIEWED"
    """
    Marked viewed, and unchanged since.
    """

    DISMISSED = "DISMISSED"
    """
    Marked viewed, and changed by a later commit.
    """

    UNVIEWED = "UNVIEWED"
    """
    Not marked viewed.
    """


class ListedFile(ValidatedJSONModel):
    """
    One file GitHub lists in a pull request.
    """

    path: PurePosixPath
    """
    The file's path in the pull request's head commit.
    """

    viewed_state: Annotated[FileViewedState, Field(alias="viewerViewedState")]
    """
    Whether the account asking has viewed it.
    """


class ListedFilesPage(ValidatedJSONModel):
    """
    One page of the files GitHub lists in a pull request.
    """

    files: Annotated[tuple[ListedFile, ...], Field(alias="nodes")]
    """
    The files on this page.
    """

    page_info: Annotated[PageInfo, Field(alias="pageInfo")]
    """
    Whether another page follows, and the cursor to request it with.
    """


class ListedPullRequest(ValidatedJSONModel):
    """
    A pull request as GitHub lists its files, at its head commit now.
    """

    head_commit: Annotated[GitCommit, CommitObjectHash(), Field(alias="headRefOid")]
    """
    The commit its head branch points at.
    """

    files: ListedFilesPage
    """
    One page of the files it changes.
    """


class ListedFilesAnswer(ValidatedJSONModel):
    """
    The result of the query reading one page of a pull request's files.
    """

    pull_request: Annotated[ListedPullRequest, Field(alias="node")]
    """
    The pull request the query names.
    """

    viewer: Author
    """
    The account asking, whose viewed states these are.
    """


# %% sending requests


@dataclass(frozen=True, kw_only=True)
class RepeatableRequestSender:
    """
    Sends GraphQL requests that are safe to send twice, each again while GitHub answers
    with a server error.
    """

    github: GitHubWriter
    """
    The writer the requests are sent through.
    """

    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    """
    When a request answered with a server error is sent again.
    """

    def attempt_send(self, *, request: GraphQLRequest) -> AttemptedGraphQLRequest:
        """
        :param request: The request to send.
        :return: Its result, or what GitHub refused it with in its last answer.
        """
        response = self.github.attempt_send(write=request)
        for delay in self.retry_policy.delays():
            if not response.is_server_error:
                break
            time.sleep(delay.total_seconds())
            response = self.github.attempt_send(write=request)
        return AttemptedGraphQLRequest.from_response(response=response)


# %% reading the listing


@dataclass(frozen=True, kw_only=True)
class FileListing:
    """
    The files GitHub lists in a pull request, as one account has viewed them.
    """

    viewer: Author
    """
    The account.
    """

    viewed_states: Mapping[PurePosixPath, FileViewedState]
    """
    Whether the account has viewed each file, by its path in the head commit.
    """

    def paths_in_state(self, *, state: FileViewedState) -> frozenset[PurePosixPath]:
        """
        :param state: A viewed state.
        :return: The files in it.
        """
        return frozenset(
            path for path, listed in self.viewed_states.items() if listed is state
        )


@dataclass(frozen=True, kw_only=True)
class FileListingReader:
    """
    Reads the files GitHub lists in a pull request, page by page.
    """

    request_sender: RepeatableRequestSender
    """
    Sends each page's request.
    """

    def read(self, *, pull_request: RestPullRequest) -> AttemptedGraphQLRequest:
        """
        :param pull_request: A pull request, as read before.
        :return: Its :class:`FileListing`, or what GitHub refused a page with.
        :raises PullRequestHeadMoved: If a page lists its files at another head commit.
        """
        listing = GraphQLListing(
            query=TextFile(path=ReviewTriageLocation.PULL_REQUEST_FILES).read(),
            read_page=lambda result: ListedFilesAnswer.from_json(data=result),
            connections={
                FilesPageVariable.CURSOR: lambda page: page.pull_request.files.page_info
            },
            variables=FilesPageRequest(
                pullRequestId=pull_request.node_identifier
            ).to_json(),
        )
        attempt = listing.attempt_pages(
            attempt=lambda request: self.request_sender.attempt_send(request=request)
        )
        if attempt.refusals:
            return AttemptedGraphQLRequest(refusals=attempt.refusals)
        for page in attempt.pages:
            if page.pull_request.head_commit != pull_request.tips.head.commit:
                raise PullRequestHeadMoved(
                    number=pull_request.number,
                    triaged_commit=pull_request.tips.head.commit,
                    head_commit=page.pull_request.head_commit,
                )
        return AttemptedGraphQLRequest(
            result=FileListing(
                viewer=attempt.pages[0].viewer,
                viewed_states={
                    file.path: file.viewed_state
                    for page in attempt.pages
                    for file in page.pull_request.files.files
                },
            )
        )
