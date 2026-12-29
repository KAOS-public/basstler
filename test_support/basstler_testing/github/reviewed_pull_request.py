"""
A pull request reviewed once, then merging an update of its base branch and changing one
file again, committed to a scratch repository, and a stand-in for what GitHub answers
about it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.client import GitHubFullReader, GitHubResponse, HttpMethod
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_changes import (
    ComparisonStart,
    PullRequestChanges,
    PullRequestChangesReader,
)
from basstler.github.repository import Repository
from basstler.github.repository_access import GitHubPath
from basstler.github.rest_models import RestReview
from basstler.github.review_models import Author
from basstler.locations import PathEnumeration
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository

# %% the sample


REVIEWED_REPOSITORY = Repository(owner="example", name="project")
"""
The repository the sample pull request is opened on.
"""


class ReviewedPullRequestPart(PathEnumeration):
    """
    The parts of the sample pull request: its four trees, its REST payload, its reviews
    and the account the credential belongs to.
    """

    BASE_TREE = DatasetLocation.REVIEWED_PULL_REQUEST / "base"
    """
    The files of the base branch the pull request started from.
    """

    REVIEWED_TREE = DatasetLocation.REVIEWED_PULL_REQUEST / "reviewed"
    """
    The files the pull request had changed when it was reviewed.
    """

    BASE_BRANCH_UPDATE = DatasetLocation.REVIEWED_PULL_REQUEST / "base-branch-update"
    """
    The files the base branch changed after the review.
    """

    HEAD_TREE = DatasetLocation.REVIEWED_PULL_REQUEST / "head"
    """
    The files the pull request changed after merging the update.
    """

    PAYLOAD = DatasetLocation.REVIEWED_PULL_REQUEST / "pull-request.json"
    """
    The pull request as REST describes it, its commits set by :class:`ReviewedHistory`.
    """

    REVIEWS = DatasetLocation.REVIEWED_PULL_REQUEST / "reviews.json"
    """
    The pull request's reviews as REST lists them, each ``commit_id`` naming a
    :class:`ReviewedHistory` commit by its field.
    """

    AUTHENTICATED_USER = (
        DatasetLocation.REVIEWED_PULL_REQUEST / "authenticated-user.json"
    )
    """
    The account the credential belongs to, as REST describes it.
    """

    def files(self) -> dict[Path, str]:
        """
        :return: The content of each file of this tree, by its path in the tree.
        """
        return {
            file.relative_to(self.value): TextFile(path=file).read()
            for file in self.value.rglob("*")
            if file.is_file()
        }

    def payload(self) -> Any:
        """
        :return: The part's JSON, parsed.
        """
        return json.loads(TextFile(path=self.value).read())


# %% a stand-in for GitHub


@dataclass(frozen=True, kw_only=True)
class ReviewedPullRequestReader(GitHubFullReader):
    """
    Answers the reads of the authenticated account and of the pull request's reviews,
    and every other read with the pull request's payload.
    """

    payload: dict[str, Any]
    """
    The pull request's REST payload.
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

    def get(self, *, path: str) -> Any:
        return self.payload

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
        if path == REVIEWED_REPOSITORY.pull_request_reviews_path(
            number=self.payload["number"]
        ):
            return [[review.to_json() for review in self.reviews]]
        return [self.payload]


# %% the history


@dataclass(frozen=True, kw_only=True)
class ReviewedHistory:
    """
    The sample pull request's history in a scratch repository.
    """

    repository: ScratchRepository
    """
    The repository holding the history.
    """

    base_branch_commit: GitCommit
    """
    The base branch's commit after its update.
    """

    reviewed_commit: GitCommit
    """
    The pull request's head commit when it was reviewed.
    """

    head_commit: GitCommit
    """
    The pull request's head commit now.
    """

    @property
    def reviews(self) -> tuple[RestReview, ...]:
        """
        The sample's reviews, each naming the commit of this history it was submitted
        against.
        """
        commits = {
            "base_branch_commit": self.base_branch_commit.object_hash,
            "reviewed_commit": self.reviewed_commit.object_hash,
            "head_commit": self.head_commit.object_hash,
        }
        return tuple(
            RestReview.from_json(
                data={**review, "commit_id": commits[review["commit_id"]]}
            )
            for review in ReviewedPullRequestPart.REVIEWS.payload()
        )

    def read(
        self,
        *,
        start: ComparisonStart,
        reviews: tuple[RestReview, ...] = (),
        account_refused: bool = False,
    ) -> PullRequestChanges:
        """
        :param start: Where the changes are read from.
        :param reviews: The pull request's reviews.
        :param account_refused: Whether GitHub refuses to name the credential's account.
        :return: The pull request's changes.
        """
        payload = ReviewedPullRequestPart.PAYLOAD.payload()
        payload["base"]["sha"] = self.base_branch_commit.object_hash
        payload["head"]["sha"] = self.head_commit.object_hash
        reader = ReviewedPullRequestReader(
            payload=payload,
            account=None
            if account_refused
            else Author.from_json(
                data=ReviewedPullRequestPart.AUTHENTICATED_USER.payload()
            ),
            reviews=reviews,
        )
        return PullRequestChangesReader(git=self.repository.git, github=reader).read(
            repository=REVIEWED_REPOSITORY, number=payload["number"], start=start
        )


def commit_tree(
    scratch_repository: ScratchRepository, tree: ReviewedPullRequestPart
) -> GitCommit:
    """
    :param scratch_repository: The repository to commit in.
    :param tree: The files the commit holds, in place of the checkout's.
    :return: The commit holding them.
    """
    scratch_repository.run_git(
        GitSubcommand.REMOVE,
        GitOption.RECURSIVE,
        GitOption.QUIET,
        GitOption.IGNORE_UNMATCHED,
        ".",
    )
    for path, text in tree.files().items():
        scratch_repository.write(relative_path=path, content=text)
    scratch_repository.commit_everything(message=tree.name)
    return scratch_repository.git.commit_at(revision=UnresolvedRevision.head)


@pytest.fixture
def reviewed_history(scratch_repository: ScratchRepository) -> ReviewedHistory:
    """
    :return: The sample history, committed.
    """
    start = commit_tree(scratch_repository, ReviewedPullRequestPart.BASE_TREE)
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "feature"
    )
    reviewed = commit_tree(scratch_repository, ReviewedPullRequestPart.REVIEWED_TREE)
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, start.object_hash
    )
    update = commit_tree(scratch_repository, ReviewedPullRequestPart.BASE_BRANCH_UPDATE)
    scratch_repository.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, "feature")
    scratch_repository.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_EDIT,
        GitOption.STRATEGY_OPTION.join_value(value="theirs"),
        update.object_hash,
    )
    head = commit_tree(scratch_repository, ReviewedPullRequestPart.HEAD_TREE)
    return ReviewedHistory(
        repository=scratch_repository,
        base_branch_commit=update,
        reviewed_commit=reviewed,
        head_commit=head,
    )
