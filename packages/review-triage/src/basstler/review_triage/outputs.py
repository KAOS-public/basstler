"""
Where a triage goes once it is made: the interface every output implements, and the
built-in outputs.
"""

from __future__ import annotations

import time
from abc import abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated

from krrood.patterns.interface import Interface
from pydantic import Field

from basstler.class_property import classproperty
from basstler.git.commit import GitCommit
from basstler.github.client import GitHubWriter, RetryPolicy
from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.graphql import GraphQLRequest
from basstler.github.graphql_listing import AttemptedGraphQLRequest, GraphQLListing
from basstler.github.review_models import PageInfo
from basstler.github.wire_form import CommitObjectHash
from basstler.json_model import ValidatedJSONModel
from basstler.review_triage.locations import ReviewTriageLocation
from basstler.progress import ProgressStep, ProgressUnit
from basstler.render_common import TemplatePage
from basstler.review_triage.declaration import TriageDeclaration
from basstler.review_triage.exceptions import PullRequestHeadMoved
from basstler.review_triage.triage import TriageOutcome
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which the Markdown report prints through.
"""

# %% the interface


class TriageOutput(Interface):
    """
    Delivers a triage outcome somewhere.
    """

    @abstractmethod
    def publish(self, *, outcome: TriageOutcome) -> None:
        """
        :param outcome: The triaged pull request.
        """


# %% the Markdown report


@dataclass(frozen=True, kw_only=True)
class MarkdownReport(TriageOutput, TemplatePage):
    """
    Prints the triage as a Markdown report to standard output.
    """

    @classproperty
    def template(cls) -> str:
        return ReviewTriageLocation.REPORT_TEMPLATE.name

    def render(self, *, outcome: TriageOutcome) -> str:
        """
        :param outcome: The triaged pull request.
        :return: The report.
        """
        return self.render_template(
            outcome=outcome, declaration_marker=TriageDeclaration.marker
        )

    def publish(self, *, outcome: TriageOutcome) -> None:
        logger.info(self.render(outcome=outcome))


@dataclass(frozen=True, kw_only=True)
class TriageSummary(MarkdownReport):
    """
    Prints only the sentence of :class:`MarkdownReport` counting the files that need
    review.
    """

    @classproperty
    def template(cls) -> str:
        """
        The template of that sentence alone.
        """
        return ReviewTriageLocation.SUMMARY_TEMPLATE.name


# %% marking files viewed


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


class ListedFile(ValidatedJSONModel):
    """
    One file GitHub lists in a pull request.
    """

    path: PurePosixPath
    """
    The file's path in the pull request's head commit.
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

    head_commit: Annotated[GitCommit, Field(alias="headRefOid"), CommitObjectHash()]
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


@dataclass(frozen=True, kw_only=True)
class ViewedFiles:
    """
    Files of one pull request to mark viewed with one request.
    """

    pull_request_node_identifier: str
    """
    What GitHub's GraphQL API identifies the pull request by.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files' paths in the pull request's head commit.
    """

    def request(self) -> GraphQLRequest:
        """
        :return: The mutation marking every file of :attr:`paths` viewed, each path
            sent with forward slashes, as GitHub separates them on every platform.
        """
        paths = {
            f"{ViewedFilesVariable.PATH_PREFIX}{position}": path.as_posix()
            for position, path in enumerate(self.paths)
        }
        document = TemplatePage.render_named_template(
            template_name=ReviewTriageLocation.MARK_FILES_AS_VIEWED_TEMPLATE.name,
            pull_request_variable=ViewedFilesVariable.PULL_REQUEST,
            path_variables=tuple(paths),
        )
        return GraphQLRequest(
            query=document,
            variables={
                ViewedFilesVariable.PULL_REQUEST: self.pull_request_node_identifier
            }
            | paths,
        )


@dataclass(frozen=True, kw_only=True)
class ViewedMarking(TriageOutput):
    """
    Marks every mechanical file GitHub lists in the pull request viewed, except those
    left for review as a sample, for the account whose credential the writer sends.

    :raises PullRequestHeadMoved: Before marking any file, if the pull request was
        pushed to since it was triaged.
    :raises GraphQLErrorsReturned: When GitHub refuses a request.
    """

    github: GitHubWriter
    """
    The writer the requests are sent through.
    """

    files_per_request: int = 50
    """
    How many files one request marks at most.
    """

    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    """
    When a request answered with a server error is sent again; reading the files or
    marking one viewed twice changes nothing, so asking again is safe.
    """

    def publish(self, *, outcome: TriageOutcome) -> None:
        refusals = self.refusals(outcome=outcome)
        if refusals:
            raise GraphQLErrorsReturned(messages=refusals)

    def refusals(self, *, outcome: TriageOutcome) -> tuple[str, ...]:
        """
        Mark the files to mark viewed that GitHub lists, stopping at the first refusal.

        :param outcome: The triaged pull request.
        :return: What GitHub refused with, empty once every listed file is marked.
        :raises PullRequestHeadMoved: If its head commit is no longer the triaged one.
        """
        listing = self.listed_paths(outcome=outcome)
        if listing.refusals:
            return listing.refusals
        to_mark = [file.change.path for file in outcome.files_to_mark_viewed]
        unlisted = [path for path in to_mark if path not in listing.result]
        if unlisted:
            logger.warning(
                "Not marked viewed, as GitHub does not list them in pull request "
                f"{outcome.pull_request.number}: {', '.join(map(str, unlisted))}"
            )
        paths = tuple(path for path in to_mark if path in listing.result)
        with ProgressStep.MARKING_VIEWED.bar(
            total=len(paths), unit=ProgressUnit.FILE
        ) as progress:
            for start in range(0, len(paths), self.files_per_request):
                batch = ViewedFiles(
                    pull_request_node_identifier=outcome.pull_request.node_identifier,
                    paths=paths[start : start + self.files_per_request],
                )
                marking = self.attempt(request=batch.request())
                if marking.refusals:
                    return marking.refusals
                progress.update(len(batch.paths))
        return ()

    def listed_paths(self, *, outcome: TriageOutcome) -> AttemptedGraphQLRequest:
        """
        :param outcome: A triaged pull request.
        :return: The paths of every file GitHub lists in it, as a frozen set.
        :raises PullRequestHeadMoved: If its head commit is no longer the triaged one.
        """
        listing = GraphQLListing(
            query=TextFile(path=ReviewTriageLocation.PULL_REQUEST_FILES).read(),
            read_page=lambda result: (
                ListedFilesAnswer.from_json(data=result).pull_request
            ),
            connections={FilesPageVariable.CURSOR: lambda page: page.files.page_info},
            variables=FilesPageRequest(
                pullRequestId=outcome.pull_request.node_identifier
            ).to_json(),
        )
        attempt = listing.attempt_pages(
            attempt=lambda request: self.attempt(request=request)
        )
        if attempt.refusals:
            return AttemptedGraphQLRequest(refusals=attempt.refusals)
        moved = next(
            (
                page
                for page in attempt.pages
                if page.head_commit != outcome.pull_request.head.commit
            ),
            None,
        )
        if moved is not None:
            raise PullRequestHeadMoved(
                number=outcome.pull_request.number,
                triaged_commit=outcome.pull_request.head.commit,
                head_commit=moved.head_commit,
            )
        return AttemptedGraphQLRequest(
            result=frozenset(
                file.path for page in attempt.pages for file in page.files.files
            )
        )

    def attempt(self, *, request: GraphQLRequest) -> AttemptedGraphQLRequest:
        """
        :param request: The request to send.
        :return: Its result, or what GitHub refused it with, after sending it again as
            :attr:`retry_policy` says while GitHub answers with a server error.
        """
        response = self.github.attempt_send(write=request)
        for delay in self.retry_policy.delays():
            if not response.is_server_error:
                break
            time.sleep(delay.total_seconds())
            response = self.github.attempt_send(write=request)
        return AttemptedGraphQLRequest.from_response(response=response)
