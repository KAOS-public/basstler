"""
Fixtures the review triage suites share: the sample rename and the sample pull request
committed to a scratch repository.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import PurePosixPath
from pathlib import Path
from typing import Any

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.github.client import (
    GitHubAttemptClient,
    GitHubFullReader,
    GitHubResponse,
    GitHubWrite,
    GitHubWriter,
    HttpMethod,
)
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.graphql import GraphQLRequest, GraphQLResponse
from basstler.github.repository_access import GitHubPath
from basstler.github.pull_request_changes import (
    MergeBaseStart,
    PullRequestChanges,
    PullRequestChangesReader,
    RestPullRequest,
    StartCommit,
    StartReason,
)
from basstler.github.repository import Repository
from basstler.github.rest_models import RestReview
from basstler.github.review_models import Author, PageInfo
from basstler.review_triage.locations import ReviewTriageLocation
from basstler.review_triage.detection import RenameDetection
from basstler.review_triage.outputs import ViewedFile
from basstler.review_triage.outputs import (
    FilesPageRequest,
    ListedFile,
    ListedFilesAnswer,
    ListedFilesPage,
    ListedPullRequest,
)
from basstler.review_triage.renames import Rename, RenameMap
from basstler.review_triage.triage import TriageOutcome

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import refusal
from basstler_testing.scratch_repository import ScratchRepository
from basstler.text_file import TextFile

from .samples import DescriptionSample, PullRequestSample, SampleTrees

# %% stand-ins for GitHub

SAMPLE_REPOSITORY = Repository(owner="example", name="project")
"""
The repository the sample pull request is opened on.
"""


@dataclass(frozen=True, kw_only=True)
class OnePullRequestReader(GitHubFullReader):
    """
    Answers every read with one pull request's payload.
    """

    payload: dict[str, Any]
    """
    The pull request's REST payload.
    """

    def get(self, *, path: str) -> Any:
        return self.payload

    def get_pages(self, *, path: str) -> list[Any]:
        return [self.payload]

    def attempt_get(self, *, path: str) -> GitHubResponse:
        return GitHubResponse(body=self.payload)


@dataclass(frozen=True, kw_only=True)
class ReviewedPullRequestReader(OnePullRequestReader):
    """
    Answers the reads of the authenticated account and of the pull request's reviews,
    and every other read with the pull request's payload.
    """

    account: Author | None
    """
    The account the credential belongs to; ``None`` for a credential GitHub names no
    account for, whose read of it is refused.
    """

    reviews: tuple[RestReview, ...]
    """
    The pull request's reviews, all listed on one page.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        if path != GitHubPath.AUTHENTICATED_USER:
            return GitHubResponse(body=self.payload)
        if self.account is None:
            return GitHubResponse(
                body=None,
                failure=GitHubRequestFailed.from_status(
                    status=HTTPStatus.FORBIDDEN,
                    detail="Resource not accessible by integration",
                    method=HttpMethod.GET,
                    path=path,
                    credential_origin=GitHubCredentialVariable.GITHUB_TOKEN,
                ),
            )
        return GitHubResponse(body=self.account.to_json())

    def get_pages(self, *, path: str) -> list[Any]:
        if path == SAMPLE_REPOSITORY.pull_request_reviews_path(
            number=self.payload["number"]
        ):
            return [[review.to_json() for review in self.reviews]]
        return [self.payload]


@dataclass(kw_only=True)
class RecordingWriter(GitHubWriter):
    """
    Records every write and answers each with the same body.
    """

    answer: dict[str, Any]
    """
    The body every write is answered with.
    """

    sent: list[GitHubWrite] = field(default_factory=list)
    """
    Every write sent, oldest first.
    """

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        self.sent.append(write)
        return GitHubResponse(body=self.answer)


@dataclass(kw_only=True)
class FileListingWriter(GitHubWriter):
    """
    Records every write, answers the query for a pull request's files with one page per
    entry of :attr:`pages`, and every other request with an empty result.
    """

    head_commit: str
    """
    The pull request's head commit the listing reports.
    """

    pages: tuple[tuple[PurePosixPath, ...], ...]
    """
    The paths on each page of the listing, first page first.
    """

    sent: list[GraphQLRequest] = field(default_factory=list)
    """
    Every request sent, oldest first.
    """

    @property
    def markings(self) -> list[GraphQLRequest]:
        """
        Every request sent other than the queries for the listing, oldest first.
        """
        listing = TextFile(path=ReviewTriageLocation.PULL_REQUEST_FILES).read()
        return [request for request in self.sent if request.query != listing]

    @property
    def marked_paths(self) -> list[PurePosixPath]:
        """
        The path of every file a mutation marked viewed, in the order they were sent.
        """
        document = ReviewTriageLocation.MARK_FILE_AS_VIEWED.read_text(encoding="utf-8")
        return [
            ViewedFile.from_json(data=request.variables).path
            for request in self.sent
            if request.query == document
        ]

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        assert isinstance(write, GraphQLRequest)
        self.sent.append(write)
        if write.query != ReviewTriageLocation.PULL_REQUEST_FILES.read_text(
            encoding="utf-8"
        ):
            return GitHubResponse(body=GraphQLResponse(data={}).to_json())
        cursor = FilesPageRequest.from_json(data=write.variables).cursor
        index = int(cursor) if cursor else 0
        next_page = index + 1
        page = ListedFilesPage(
            tuple(ListedFile(path) for path in self.pages[index]),
            PageInfo(next_page < len(self.pages), str(next_page)),
        )
        answer = ListedFilesAnswer(ListedPullRequest(self.head_commit, page))
        return GitHubResponse(body=GraphQLResponse(data=answer.to_json()).to_json())


def listing_of(triage: TriageOutcome) -> FileListingWriter:
    """
    :param triage: A triaged pull request.
    :return: A listing of every file it changes, on one page, at its triaged head.
    """
    return FileListingWriter(
        head_commit=triage.pull_request.head.commit,
        pages=(tuple(file.change.path for file in triage.files),),
    )


@dataclass(kw_only=True)
class RefusingWriter(GitHubWriter):
    """
    Refuses every write with one status.
    """

    status: HTTPStatus
    """
    The status every write is refused with.
    """

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        return refusal(self.status, write.method, write.path)


@dataclass(kw_only=True)
class FlakyWriter(FileListingWriter):
    """
    Lists the pull request's files, and answers the first markings with a server error.
    """

    failures: int = 0
    """
    How many of the first markings are answered with a server error.
    """

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        answer = super().attempt_send(write=write)
        if write in self.markings and len(self.markings) <= self.failures:
            return refusal(HTTPStatus.BAD_GATEWAY, write.method, write.path)
        return answer


def flaky_listing_of(triage: TriageOutcome, failures: int) -> FlakyWriter:
    """
    :param triage: A triaged pull request.
    :param failures: How many of the first markings fail.
    :return: A listing of every file it changes that fails the first markings.
    """
    listing = listing_of(triage)
    return FlakyWriter(
        head_commit=listing.head_commit, pages=listing.pages, failures=failures
    )


WORKFLOW_REPOSITORY_DETAILS: dict[str, Any] = json.loads(
    DatasetLocation.REPOSITORY_TRUNK_DEFAULT_BRANCH.read_text(encoding="utf-8")
)
"""
The resource the stand-in workflow repository answers with.
"""


@dataclass(kw_only=True)
class WorkflowRepositoryClient(GitHubAttemptClient):
    """
    Answers a repository's resource and records every write, refusing either when told.
    """

    read_refusal: HTTPStatus | None = None
    """
    The status reading the repository is refused with, ``None`` to answer it.
    """

    write_refusal: HTTPStatus | None = None
    """
    The status every write is refused with, ``None`` to accept it.
    """

    sent: list[GitHubWrite] = field(default_factory=list)
    """
    Every write sent, oldest first.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        if self.read_refusal is not None:
            return refusal(self.read_refusal, HttpMethod.GET, path)
        return GitHubResponse(body=WORKFLOW_REPOSITORY_DETAILS)

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        self.sent.append(write)
        if self.write_refusal is not None:
            return refusal(self.write_refusal, write.method, write.path)
        return GitHubResponse(body=None)


# %% fixtures


@pytest.fixture
def old_name_renamed() -> RenameMap:
    """
    :return: The renames of the samples: ``old_name`` to ``new_name``.
    """
    return RenameMap(
        renames=(Rename(old="old_name", new="new_name", found_by=RenameDetection()),)
    )


def commit_trees(
    scratch_repository: ScratchRepository,
    base_files: dict[Path, str],
    head_files: dict[Path, str],
    head_message: str = "head",
) -> CommitRange:
    """
    Commit a base tree, then a head tree replacing it.

    :param scratch_repository: The repository to commit in.
    :param base_files: The base tree's files, by path.
    :param head_files: The head tree's files, by path.
    :param head_message: The head commit's message.
    :return: The two commits.
    """
    for path, text in base_files.items():
        scratch_repository.write(relative_path=path, content=text)
    scratch_repository.commit_everything(message="base")
    base_commit = scratch_repository.git.commit_at(reference="HEAD")
    scratch_repository.run_git("rm", "-r", "--quiet", ".")
    for path, text in head_files.items():
        scratch_repository.write(relative_path=path, content=text)
    scratch_repository.commit_everything(message=head_message)
    return CommitRange(
        git=scratch_repository.git,
        base_commit=GitCommit(object_hash=base_commit),
        head_commit=GitCommit(
            object_hash=scratch_repository.git.commit_at(reference="HEAD")
        ),
    )


def committed_pull_request(
    scratch_repository: ScratchRepository,
    base: SampleTrees,
    head: SampleTrees,
    head_message: str = "head",
) -> PullRequestChanges:
    """
    :param scratch_repository: The repository to commit in.
    :param base: The sample's base tree.
    :param head: The sample's head tree.
    :param head_message: The head commit's message.
    :return: The sample pull request between the two trees, once committed.
    """
    return pull_request_between(
        commit_trees(scratch_repository, base.files(), head.files(), head_message)
    )


def pull_request_between(commits: CommitRange) -> PullRequestChanges:
    """
    :param commits: A base and a head commit.
    :return: The sample pull request between them.
    """
    payload = PullRequestSample.PAYLOAD.payload()
    payload["base"]["sha"] = commits.base_commit.object_hash
    payload["head"]["sha"] = commits.head_commit.object_hash
    return PullRequestChanges(
        pull_request=RestPullRequest.from_json(data=payload),
        commits=commits,
        files=commits.file_versions(),
        start=StartCommit(commit=commits.base_commit, reason=StartReason.MERGE_BASE),
    )


def committed_payload(
    scratch_repository: ScratchRepository, sample: type[SampleTrees]
) -> dict[str, Any]:
    """
    Commit a sample's base tree, then its head tree on top.

    :param scratch_repository: The repository to commit in.
    :param sample: The sample whose trees are committed.
    :return: The sample pull request's payload, naming the two commits.
    """
    commits = commit_trees(
        scratch_repository, sample.base_tree.files(), sample.head_tree.files()
    )
    payload = PullRequestSample.PAYLOAD.payload()
    payload["base"]["sha"] = commits.base_commit.object_hash
    payload["head"]["sha"] = commits.head_commit.object_hash
    return payload


@pytest.fixture
def sample_payload(scratch_repository: ScratchRepository) -> dict[str, Any]:
    """
    :return: The sample pull request's payload, once its trees are committed.
    """
    return committed_payload(scratch_repository, PullRequestSample)


def read_sample(
    scratch_repository: ScratchRepository,
    payload: dict[str, Any],
    description: DescriptionSample,
) -> PullRequestChanges:
    """
    :param scratch_repository: The repository the sample is committed in.
    :param payload: The sample's payload.
    :param description: The description the pull request carries.
    :return: The sample pull request read with that description.
    """
    payload["body"] = description.read()
    return PullRequestChangesReader(
        git=scratch_repository.git, github=OnePullRequestReader(payload=payload)
    ).read(
        repository=SAMPLE_REPOSITORY, number=payload["number"], start=MergeBaseStart()
    )


@pytest.fixture
def sample_changes(
    scratch_repository: ScratchRepository, sample_payload: dict[str, Any]
) -> PullRequestChanges:
    """
    :return: The sample pull request, its description declaring nothing.
    """
    return read_sample(
        scratch_repository, sample_payload, DescriptionSample.WITHOUT_DECLARATION
    )
