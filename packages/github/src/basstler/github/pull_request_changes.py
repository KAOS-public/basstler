"""
A pull request as GitHub's REST API describes it, and the files it changes, as git reads
them.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from krrood.patterns.called_positionally import called_positionally
from krrood.patterns.interface import Interface
from pydantic import Field, model_validator

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_reference import ReferenceNamespace
from basstler.github.client import GitHubFullReader
from basstler.github.repository import Repository
from basstler.github.repository_access import GitHubPath
from basstler.github.rest_models import RestReview
from basstler.github.review_models import Author
from basstler.github.states import ReviewState
from basstler.github.web_url import AbsentAsEmpty
from basstler.github.wire_form import CommitObjectHash
from basstler.json_model import ValidatedJSONModel

# %% the pull request


class RepositoryName(ValidatedJSONModel):
    """
    A repository as a pull request's end names it.
    """

    full_name: str
    """
    The repository as ``owner/name``.
    """

    @property
    def repository(self) -> Repository:
        """
        The repository it names.
        """
        return Repository.parse(text=self.full_name)


class BranchTip(ValidatedJSONModel):
    """
    One end of a pull request: a branch and the commit it points at.
    """

    named_repository: Annotated[RepositoryName | None, Field(alias="repo")]
    """
    The repository holding the branch, ``None`` once it is deleted.
    """

    commit: Annotated[GitCommit, Field(alias="sha"), CommitObjectHash()]
    """
    The commit the branch points at.
    """

    branch: Annotated[str, Field(alias="ref")]
    """
    The branch's name.
    """


class RestPullRequest(ValidatedJSONModel):
    """
    One pull request as REST describes it, read for its description and its two ends.
    """

    number: int
    """
    Its number in its repository.
    """

    node_identifier: Annotated[str, Field(alias="node_id")]
    """
    What GitHub's GraphQL API identifies it by.
    """

    description: Annotated[str, AbsentAsEmpty(), Field(alias="body")]
    """
    Its description, in Markdown; empty when it has none.
    """

    tips: BaseAndHead[BranchTip]
    """
    The branch it merges into and the branch carrying its changes.
    """

    @called_positionally
    @model_validator(mode="before")
    @classmethod
    def read_tips(cls, data: Any) -> Any:
        """
        :param data: The pull request, which a payload names each end of under a key of
            its own.
        :return: It, with both ends together.
        """
        if not isinstance(data, dict):
            return data
        return {**data, "tips": {"base": data["base"], "head": data["head"]}}

    @property
    def head_reference(self) -> str:
        """
        The ref the base repository keeps the pull request's head commit under.
        """
        return f"{ReferenceNamespace.PULL_REQUESTS}/{self.number}/head"


# %% where the changes are read from


@dataclass(frozen=True, kw_only=True)
class FetchedPullRequest:
    """
    A pull request whose commits a checkout holds, with where it was read from.
    """

    git: GitCommandRunner
    """
    The checkout holding its commits.
    """

    github: GitHubFullReader
    """
    Where it was read from.
    """

    repository: Repository
    """
    The repository it is opened on.
    """

    pull_request: RestPullRequest
    """
    The pull request.
    """

    @property
    def merge_base(self) -> GitCommit:
        """
        The commit its whole change is read from.
        """
        return self.git.merge_base(
            first=self.pull_request.tips.base.commit,
            second=self.pull_request.tips.head.commit,
        )

    @property
    def head_commit(self) -> GitCommit:
        """
        The commit its head branch points at.
        """
        return self.pull_request.tips.head.commit

    def changes_since(self, *, start: ComparisonStart) -> PullRequestChanges:
        """
        :param start: Where the changes are read from.
        :return: The pull request and the changes of the files it changes.
        """
        whole_change = CommitRange(
            git=self.git,
            end_commits=BaseAndHead(base=self.merge_base, head=self.head_commit),
        )
        start_commit = start.start_commit(fetched=self)
        if start_commit.commit == whole_change.end_commits.base:
            return PullRequestChanges(
                pull_request=self.pull_request,
                commits=whole_change,
                files=whole_change.file_versions(),
                start=start_commit,
            )
        commits = CommitRange(
            git=self.git,
            end_commits=BaseAndHead(base=start_commit.commit, head=self.head_commit),
        )
        own_paths = frozenset(change.path for change in whole_change.file_changes())
        return PullRequestChanges(
            pull_request=self.pull_request,
            commits=commits,
            files=commits.file_versions(paths=own_paths),
            start=start_commit,
        )


class StartReason(StrEnum):
    """
    Why the changes are read from the commit they start at, as the report says it.
    """

    MERGE_BASE = "the merge base"
    """
    The whole change is read.
    """

    GIVEN_COMMIT = "the commit given"
    """
    The commit was named on the command line.
    """

    LAST_COMMITS = "the commit before the last commits"
    """
    Only the pull request's last commits are read.
    """

    LAST_REVIEW = "your last review"
    """
    The commit is the head the viewer's last submitted review was made against.
    """

    VIEWED_FILES = "where you last viewed each file"
    """
    Each file is read from the head the viewer last viewed it at, else the merge base.
    """


@dataclass(frozen=True, kw_only=True)
class StartCommit:
    """
    The commit a pull request's changes are read from, and why.
    """

    commit: GitCommit
    """
    The commit.
    """

    reason: StartReason
    """
    Why the changes start there.
    """


class ComparisonStart(Interface):
    """
    The commit a pull request's changes are read from.
    """

    @abstractmethod
    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        """
        :param fetched: The pull request, its commits in the checkout.
        :return: The commit its changes are read from.
        """


@dataclass(frozen=True, kw_only=True)
class MergeBaseStart(ComparisonStart):
    """
    The pull request's merge base, from which its whole change is read.
    """

    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        return StartCommit(commit=fetched.merge_base, reason=StartReason.MERGE_BASE)


@dataclass(frozen=True, kw_only=True)
class CommitStart(ComparisonStart):
    """
    A commit given, such as the head commit a reviewer last read.
    """

    revision: Revision
    """
    The commit, resolved or not.
    """

    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        return StartCommit(
            commit=fetched.git.commit_at(revision=self.revision),
            reason=StartReason.GIVEN_COMMIT,
        )


@dataclass(frozen=True, kw_only=True)
class LastCommitsStart(ComparisonStart):
    """
    The commit before the pull request's last commits, following first parents from its
    head, so a merge into it counts as one commit.
    """

    count: int
    """
    How many of its last commits the changes span.
    """

    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        return StartCommit(
            commit=fetched.git.commit_at(
                revision=UnresolvedRevision(
                    expression=f"{fetched.pull_request.tips.head.commit}~{self.count}"
                )
            ),
            reason=StartReason.LAST_COMMITS,
        )


@dataclass(frozen=True, kw_only=True)
class LastReviewStart(ComparisonStart):
    """
    The head commit of the last review the credential's account submitted on the pull
    request, else its merge base, as for a credential GitHub names no account for, such
    as an Actions token.
    """

    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        account = fetched.github.attempt_get(path=GitHubPath.AUTHENTICATED_USER)
        if account.is_forbidden:
            return MergeBaseStart().start_commit(fetched=fetched)
        viewer = Author.from_json(data=account.raise_if_failed()).login
        reviewed_commits = [
            review.commit
            for page in fetched.github.get_pages(
                path=fetched.repository.pull_request_reviews_path(
                    number=fetched.pull_request.number
                )
            )
            for review in (RestReview.from_json(data=item) for item in page)
            if review.author.login == viewer
            and review.state != ReviewState.PENDING
            and review.commit is not None
        ]
        if not reviewed_commits:
            return MergeBaseStart().start_commit(fetched=fetched)
        commit = reviewed_commits[-1]
        if fetched.git.commit_or_none(revision=commit) is None:
            fetched.git.fetch(commit.object_hash, remote=fetched.repository.clone_url)
        return StartCommit(commit=commit, reason=StartReason.LAST_REVIEW)


# %% the pull request with its changes


@dataclass(frozen=True, kw_only=True)
class PullRequestChanges:
    """
    A pull request and the files it changes.
    """

    pull_request: RestPullRequest
    """
    The pull request.
    """

    commits: CommitRange
    """
    The commits its change runs between, from the commit the changes are read from to
    its head commit.
    """

    files: tuple[FileVersions, ...]
    """
    Every file it changes.
    """

    start: StartCommit
    """
    The commit the changes are read from, and why.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestChangesReader:
    """
    Reads pull requests of GitHub and their changes in one checkout.
    """

    git: GitCommandRunner
    """
    The checkout the changes are read in.
    """

    github: GitHubFullReader
    """
    Where the pull request is read from.
    """

    def read(
        self, *, repository: Repository, number: int, start: ComparisonStart
    ) -> PullRequestChanges:
        """
        :param repository: The repository the pull request is opened on.
        :param number: The pull request's number.
        :param start: Where the changes are read from.
        :return: The pull request and the changes of the files it changes, its commits
            fetched first as :meth:`fetch` says.
        """
        fetched = self.fetch(repository=repository, number=number)
        return fetched.changes_since(start=start)

    def fetch(self, *, repository: Repository, number: int) -> FetchedPullRequest:
        """
        :param repository: The repository the pull request is opened on.
        :param number: The pull request's number.
        :return: The pull request, its commits fetched when the checkout lacks either
            end.
        """
        pull_request = RestPullRequest.from_json(
            data=self.github.get(path=repository.pull_request_path(number=number))
        )
        if None in (
            self.git.commit_or_none(revision=pull_request.tips.base.commit),
            self.git.commit_or_none(revision=pull_request.tips.head.commit),
        ):
            self.git.fetch(
                pull_request.head_reference,
                pull_request.tips.base.branch,
                remote=repository.clone_url,
            )
        return FetchedPullRequest(
            git=self.git,
            github=self.github,
            repository=repository,
            pull_request=pull_request,
        )
