"""
Replaying the recorded GraphQL and REST responses and job logs the upstream-reviews
suites read, captured from a real pull request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from basstler.github.client import (
    GitHubAttemptReader,
    GitHubReader,
    GitHubResponse,
    HttpMethod,
)
from basstler.github.pull_request_models import (
    ReviewThreadsPageResult,
)
from basstler.github.repository import HasRepository, Repository
from basstler.github.rest_models import CheckRunAnnotation
from basstler.upstream_reviews.clients import (
    GraphQLClient,
    JobOutputReader,
)

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import refusal

RECORDED_RESPONSE_DIRECTORY = DatasetLocation.UPSTREAM_REVIEW_RESPONSES.value
"""
Where the recorded GraphQL responses and job logs live.
"""


class RecordedResponse(StrEnum):
    """
    The recorded responses the tests replay, named by their filename stem.
    """

    PULL_REQUEST_PAGE_ONE = "pull_request_page_one"
    PULL_REQUEST_PAGE_TWO = "pull_request_page_two"
    PULL_REQUEST_CHECKS_PAGE_ONE = "pull_request_checks_page_one"
    PULL_REQUEST_CHECKS_PAGE_TWO = "pull_request_checks_page_two"
    PULL_REQUEST_WITHOUT_CHECKS = "pull_request_without_checks"
    PULL_REQUEST_WITH_DRAFTS = "pull_request_with_drafts"
    BRANCH_PULL_REQUESTS = "branch_pull_requests"
    BRANCH_PULL_REQUESTS_FOREIGN_OWNER = "branch_pull_requests_foreign_owner"
    BRANCH_PULL_REQUESTS_NONE = "branch_pull_requests_none"

    def load(self) -> dict[str, Any]:
        """:return: The recorded ``data`` object this response holds."""
        return json.loads(
            (RECORDED_RESPONSE_DIRECTORY / f"{self}.json").read_text(encoding="utf-8")
        )

    def recorded(self, *, upstream: Repository) -> ReviewThreadsPageResult:
        """
        Read this pull request page through the same model the production code uses.

        Lets a test reach recorded values as typed attributes rather than indexing the
        raw data at the call site.

        :param upstream: The repository the page was recorded from.
        :return: The recorded page.
        """
        return ReviewThreadsPageResult.from_json(
            data=self.load(), read=HasRepository(repository=upstream)
        )


@dataclass(frozen=True, kw_only=True)
class RecordedCall:
    """
    One query the reader executed, kept so a test can assert on it.
    """

    query: str
    """
    The GraphQL document that was sent.
    """

    variables: dict[str, Any]
    """
    The variables it was sent with.
    """


@dataclass(kw_only=True)
class ReplayingClient(GraphQLClient):
    """
    A client that returns queued responses instead of calling GitHub.

    Records every call it was given, so a test can assert the exact request the reader
    made.
    """

    responses: list[dict[str, Any]]
    """
    The responses still to be returned, in order.
    """

    calls: list[RecordedCall] = field(default_factory=list)
    """
    Every call the reader executed, oldest first.
    """

    def execute(self, *, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        """
        Return the next queued data.

        :param query: The GraphQL document, recorded for assertions.
        :param variables: The GraphQL variables, recorded for assertions.
        :return: The next queued data.
        """
        self.calls.append(RecordedCall(query=query, variables=variables))
        return self.responses.pop(0)


class RecordedJobLog(StrEnum):
    """
    The recorded job logs the tests read, named by their filename stem.
    """

    FAILED_JOB = "failed_job"
    FAILED_JOB_WITHOUT_SUMMARY = "failed_job_without_summary"
    FAILED_FORMATTING_CHECK = "failed_formatting_check"

    def load(self) -> str:
        """:return: The recorded log, exactly as recorded."""
        return (RECORDED_RESPONSE_DIRECTORY / f"{self}.log").read_text(encoding="utf-8")


@dataclass(frozen=True, kw_only=True)
class RecordedFailedJobCall:
    """
    One job log the reader asked for, kept so a test can assert on it.
    """

    repository: Repository
    """
    The repository it was asked of.
    """

    job_identifier: int
    """
    The job it named.
    """


@dataclass(kw_only=True)
class ReplayingJobOutputReader(JobOutputReader):
    """
    A failed-job reader that answers from recorded logs and annotations instead of
    calling GitHub, refusing every job it holds no recording of.

    Records every log read, so a test can assert which job the reader went after and in
    which repository.
    """

    logs: dict[int, str] = field(default_factory=dict)
    """
    The log each job identifier answers with.
    """

    annotations: dict[int, list[CheckRunAnnotation]] = field(default_factory=dict)
    """
    The annotations each job identifier answers with.
    """

    calls: list[RecordedFailedJobCall] = field(default_factory=list)
    """
    Every log read that was asked for, oldest first.
    """

    def read_job_log(
        self, *, repository: Repository, job_identifier: int
    ) -> str | None:
        self.calls.append(
            RecordedFailedJobCall(repository=repository, job_identifier=job_identifier)
        )
        return self.logs.get(job_identifier)

    def read_check_annotations(
        self, *, repository: Repository, job_identifier: int
    ) -> list[CheckRunAnnotation] | None:
        return self.annotations.get(job_identifier)


REST_RESPONSE_DIRECTORY = RECORDED_RESPONSE_DIRECTORY / "rest"
"""
Where the recorded REST responses live, each exactly as ``gh api`` prints it - a
paginated route's as the list of pages ``--slurp`` collects.
"""


class RecordedRestResponse(StrEnum):
    """
    The recorded REST responses, named by their filename stem.

    They describe the same pull request the GraphQL recordings do, so the two readers
    can be held to the same answer.
    """

    PULL_REQUEST = "pull_request"
    REVIEWS = "reviews"
    REVIEWS_WITH_A_DRAFT = "reviews_with_a_draft"
    REVIEW_COMMENTS = "review_comments"
    REVIEW_COMMENTS_WITH_DRAFTS = "review_comments_with_drafts"
    REVIEW_THREADS = "review_threads"
    REVIEW_THREADS_WITH_DRAFTS = "review_threads_with_drafts"
    CHECK_RUNS = "check_runs"
    CHECK_RUNS_NONE = "check_runs_none"
    CHECK_RUNS_NONE_TESTED = "check_runs_none_tested"
    STATUS = "status"
    STATUS_NONE = "status_none"
    PULL_REQUESTS_FOR_BRANCH = "pull_requests_for_branch"
    PULL_REQUESTS_FOR_BRANCH_FOREIGN_OWNER = "pull_requests_for_branch_foreign_owner"
    PULL_REQUESTS_FOR_BRANCH_NONE = "pull_requests_for_branch_none"

    def load(self) -> Any:
        """:return: The recorded response."""
        return json.loads(
            (REST_RESPONSE_DIRECTORY / f"{self}.json").read_text(encoding="utf-8")
        )


@dataclass(kw_only=True)
class ReplayingRestClient(GitHubReader, GitHubAttemptReader):
    """
    A REST client that answers each path from a recorded response instead of calling
    GitHub.

    Records every path asked for, so a test can assert the exact request made.
    """

    responses: dict[str, Any]
    """
    The response each path answers with.
    """

    calls: list[str] = field(default_factory=list)
    """
    Every path asked for, oldest first.
    """

    def get(self, *, path: str) -> Any:
        """
        :param path: The REST path, recorded for assertions.
        :return: The response recorded for it.
        """
        self.calls.append(path)
        return self.responses[path]

    def get_pages(self, *, path: str) -> list[Any]:
        """
        :param path: The REST path, recorded for assertions.
        :return: The pages recorded for it.
        """
        self.calls.append(path)
        return self.responses[path]

    def attempt_get(self, *, path: str) -> GitHubResponse:
        """
        :param path: The REST path, recorded for assertions.
        :return: The response recorded for it, as an answer that succeeded; a refusal
            as not found where none is recorded.
        """
        if path not in self.responses:
            self.calls.append(path)
            return refusal(HTTPStatus.NOT_FOUND, HttpMethod.GET, path)
        return GitHubResponse(body=self.get(path=path))
