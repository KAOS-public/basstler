"""
A pull request's live GitHub state, as ``pr_data.json`` records it, and the state an
item is classified into from it.

pr-data-fetching.md gives the file's shape and how a session gathers it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from basstler.github.account import GitHubAccount
from basstler.github.constants import MergeableState
from basstler.github.exceptions import (
    GitHubRateLimitReached,
    GitHubRequestFailed,
    MalformedPullRequestDataError,
    MissingMergeTimestampError,
)
from basstler.github.pull_request_description import PullRequestDescription
from basstler.github.pull_request_record import (
    PullRequestField,
    PullRequestHead,
    PullRequestHeadKey,
)
from basstler.github.pull_request_record import (
    PullRequestRecord as PullRequestAPIRecord,
)
from basstler.github.repository import Repository
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.github.tooling_labels import GitHubLabel

# %% classified state


class LiveState(StrEnum):
    """
    An item's live GitHub pull request state, classified fresh on every run.

    :attr:`NO_PULL_REQUEST` is a real member, not represented as ``None``: "this item
    has no pull request yet" is itself a meaningful, displayable state (with its own
    label and CSS class) rather than an absence value every caller would otherwise have
    to special-case around the enum.
    """

    NO_PULL_REQUEST = "none"
    MERGED = "merged"
    OPEN_DRAFT = "open_draft"
    OPEN_READY = "open_ready"
    CLOSED_UNMERGED = "closed_unmerged"
    NOT_FOUND = "not_found"
    REPOSITORY_UNREADABLE = "repository_unreadable"
    NOT_CHECKED = "not_checked"

    @property
    def display_label(self) -> str:
        """
        The human-readable label shown on the plan site for this state.
        """
        match self:
            case LiveState.NO_PULL_REQUEST:
                return "No pull request yet"
            case LiveState.MERGED:
                return "Merged"
            case LiveState.OPEN_DRAFT:
                return "Open · Draft"
            case LiveState.OPEN_READY:
                return "Open · Ready"
            case LiveState.CLOSED_UNMERGED:
                return "Closed (unmerged)"
            case LiveState.NOT_FOUND:
                return "Not found on GitHub"
            case LiveState.REPOSITORY_UNREADABLE:
                return "Repository unreadable"
            case LiveState.NOT_CHECKED:
                return "Not checked"

    @classmethod
    def classify(
        cls,
        *,
        pull_request_number: int | None,
        repository: Repository,
        live_pull_requests: LivePullRequests,
    ) -> LiveState:
        """
        Classify one item's live GitHub state from its pull request number and
        repository.

        :param pull_request_number: The item's tracked pull request number, or ``None``
            if it has no pull request yet.
        :param repository: The repository to look the pull request up in.
        :param live_pull_requests: What was read of every repository referenced by the
            plan's items.
        :return: The classified state.
        """
        if pull_request_number is None:
            return LiveState.NO_PULL_REQUEST
        read_failure = live_pull_requests.read_failures.get(repository)
        if isinstance(read_failure, GitHubRateLimitReached):
            return LiveState.NOT_CHECKED
        if read_failure is not None:
            return LiveState.REPOSITORY_UNREADABLE
        repository_pull_requests = live_pull_requests.pull_requests_by_repository.get(
            repository, {}
        )
        pull_request = repository_pull_requests.get(str(pull_request_number))
        if pull_request is None:
            return LiveState.NOT_FOUND
        if pull_request.was_merged:
            return LiveState.MERGED
        if pull_request.state is RestPullRequestState.CLOSED:
            return LiveState.CLOSED_UNMERGED
        if pull_request.draft:
            return LiveState.OPEN_DRAFT
        return LiveState.OPEN_READY


# %% pr_data.json records


@dataclass(kw_only=True)
class PullRequestRecord:
    """
    The live GitHub state of one pull request, as gathered by the skill.
    """

    state: RestPullRequestState
    """
    GitHub's own coarse-grained state.
    """

    draft: bool = False
    """
    Whether the pull request is currently a draft.
    """

    merged_at: datetime | None = None
    """
    The pull request's merge timestamp, or ``None`` if GitHub never recorded a merge
    through its own merge API.
    """

    labels: list[str] = field(default_factory=list)
    """
    The pull request's raw GitHub labels, including ones this codebase does not know;
    :attr:`identified_labels` holds those it recognizes, such as the
    :attr:`GitHubLabel.MERGED` label :meth:`was_merged` reads.
    """

    upstream_link: str | None = None
    """
    The URL of the upstream pull request a maintenance pass linked in the pull request's
    description, ``None`` while none is linked.
    """

    is_listed_upstream: bool | None = False
    """
    Whether the upstream lists an open pull request opened from the pull request's
    branch, ``None`` for one in a fork whose upstream was not read.
    """

    head_commit: str | None = None
    """
    The commit the pull request's head branch points at, ``None`` when the source it was
    read from does not say.
    """

    assignees: list[str] = field(default_factory=list)
    """
    The logins of the accounts the pull request is assigned to.
    """

    head_repository: Repository | None = None
    """
    The repository the pull request's own branch lives in, ``None`` when it is deleted
    or the source it was read from does not say.
    """

    base: str | None = None
    """
    The branch the pull request merges into, ``None`` when the source it was read from
    does not say.
    """

    title: str | None = None
    """
    The pull request's title, ``None`` when the source it was read from does not say.
    """

    merges_into_default_branch: bool | None = None
    """
    Whether :attr:`base` is its repository's default branch rather than another pull
    request's branch, ``None`` when the source it was read from does not say.
    """

    check_state: CombinedCheckState | None = None
    """
    The verdict over the checks reported on :attr:`head_commit`, ``None`` while they
    were not read.
    """

    landed_upstream: bool | None = None
    """
    Whether GitHub's comparison shows every commit of the head in the upstream's default
    branch and some commit beyond the pull request's own base; ``None`` while it was not
    read.
    """

    mergeable_state: MergeableState | None = None
    """
    GitHub's verdict on whether the pull request conflicts with its base, ``None`` while
    it was not read.
    """

    changed_line_count: int | None = None
    """
    How many lines the pull request adds and deletes together, ``None`` while they were
    not read.
    """

    unresolved_review_thread_count: int | None = None
    """
    How many of the pull request's review threads are known not to be resolved, ``None``
    while it is unknown whether any is.
    """

    unresolved_thread_openings: tuple[int | None, ...] | None = None
    """
    The identifier of the comment that began each of those threads, ``None`` for a
    comment not read, and as a whole while it is unknown which threads there are.
    """

    author: GitHubAccount | None = None
    """
    The account that opened the pull request, ``None`` when the source it was read from
    does not say.
    """

    requested_reviewers: list[GitHubAccount] | None = None
    """
    The accounts asked to review the pull request, ``None`` when the source it was read
    from does not say.
    """

    review_count: int | None = None
    """
    How many reviews were submitted on the pull request, ``None`` while they were not
    read.
    """

    @property
    def identified_labels(self) -> frozenset[GitHubLabel]:
        """The subset of :attr:`labels` that match a known
        :class:`GitHubLabel` - any other raw label this pull request
        happens to carry is silently excluded, not an error, since
        :attr:`labels` is deliberately not limited to labels this codebase
        recognizes."""
        known_values = {member.value for member in GitHubLabel}
        return frozenset(
            GitHubLabel(label) for label in self.labels if label in known_values
        )

    @classmethod
    def from_mapping(cls, *, data: dict[str, Any]) -> PullRequestRecord:
        """
        Build a record from one entry of ``pr_data.json``, whose closed entry must carry
        ``merged_at``, ``null`` included.

        :raises MissingMergeTimestampError: If a closed entry omits ``merged_at``.
        """
        state = RestPullRequestState(data[PullRequestField.STATE.key])
        if (
            state is RestPullRequestState.CLOSED
            and PullRequestField.MERGED_AT.key not in data
        ):
            raise MissingMergeTimestampError()
        merged_at = data.get(PullRequestField.MERGED_AT.key)
        return cls(
            state=state,
            draft=data.get(PullRequestField.DRAFT.key, False),
            merged_at=datetime.fromisoformat(merged_at) if merged_at else None,
            labels=list(data.get(PullRequestField.LABELS.key) or []),
            upstream_link=PullRequestDescription(
                text=data.get(PullRequestField.BODY.key) or ""
            ).upstream_link,
        )

    @classmethod
    def from_api(cls, *, api_record: PullRequestAPIRecord) -> PullRequestRecord:
        """
        Read one pull request object as the REST pulls API answers it.

        :param api_record: The pull request, as the API describes it.
        :return: The fields the plan site classifies it by.
        """
        number = PullRequestField.NUMBER.read(record=api_record)
        record = cls.from_mapping(
            data={
                pull_request_field.key: pull_request_field.read(
                    record=api_record, number=number
                )
                for pull_request_field in (
                    PullRequestField.STATE,
                    PullRequestField.DRAFT,
                    PullRequestField.MERGED_AT,
                    PullRequestField.LABELS,
                    PullRequestField.BODY,
                )
            }
        )
        mergeable_state = PullRequestField.MERGEABLE_STATE.read(
            record=api_record, number=number
        )
        reviewer_logins = PullRequestField.REQUESTED_REVIEWERS.read(
            record=api_record, number=number
        )
        author_login = PullRequestField.AUTHOR.read(record=api_record, number=number)
        changed_lines = [
            PullRequestField.ADDITIONS.read(record=api_record, number=number),
            PullRequestField.DELETIONS.read(record=api_record, number=number),
        ]
        return dataclasses.replace(
            record,
            mergeable_state=(
                None if mergeable_state is None else MergeableState(mergeable_state)
            ),
            changed_line_count=None if None in changed_lines else sum(changed_lines),
            head_commit=PullRequestHead.commit_in(record=api_record),
            head_repository=PullRequestHead.repository_in(record=api_record),
            assignees=PullRequestField.ASSIGNEES.read(record=api_record, number=number)
            or [],
            author=(
                None if author_login is None else GitHubAccount(login=author_login)
            ),
            requested_reviewers=(
                None
                if reviewer_logins is None
                else [GitHubAccount(login=login) for login in reviewer_logins]
            ),
            base=PullRequestField.BASE.read(record=api_record, number=number),
            title=PullRequestField.TITLE.read(record=api_record, number=number),
            merges_into_default_branch=cls.merges_into_default_branch_of(
                api_record=api_record
            ),
        )

    @staticmethod
    def merges_into_default_branch_of(
        *, api_record: PullRequestAPIRecord
    ) -> bool | None:
        """
        :param api_record: The pull request, as the API describes it.
        :return: Whether its base is its repository's default branch, ``None`` when the
            record does not describe the base's repository.
        """
        base = api_record.get(PullRequestField.BASE.key)
        if not isinstance(base, Mapping):
            return None
        repository = base.get(PullRequestHeadKey.HEAD_REPOSITORY)
        if not isinstance(repository, Mapping):
            return None
        return base.get(PullRequestHeadKey.REFERENCE) == repository.get(
            PullRequestHeadKey.DEFAULT_BRANCH
        )

    @property
    def has_unread_checks(self) -> bool:
        """
        Whether the pull request is open at a known commit whose checks were not read.
        """
        return (
            self.state is RestPullRequestState.OPEN
            and self.head_commit is not None
            and self.check_state is None
        )

    @property
    def has_unread_mergeable_state(self) -> bool:
        """
        Whether the pull request is open and out of draft with its mergeable state not
        read.
        """
        return (
            self.state is RestPullRequestState.OPEN
            and not self.draft
            and self.mergeable_state is None
        )

    def conflicts_with_base(self, *, needs_resolution_label: str) -> bool:
        """
        :param needs_resolution_label: The label marking a pull request that conflicts.
        :return: Whether the pull request conflicts with its base: GitHub's verdict
            where :attr:`mergeable_state` holds one, the label while it does not.
        """
        if self.mergeable_state in (None, MergeableState.UNKNOWN):
            return needs_resolution_label in self.labels
        return self.mergeable_state is MergeableState.DIRTY

    @property
    def is_under_review_upstream(self) -> bool | None:
        """
        Whether the pull request lands through an upstream one last seen open, by its
        link or by the upstream's own listing; ``None`` without a link while the
        upstream was not read.
        """
        return self.upstream_link is not None or self.is_listed_upstream

    def waits_for(self, *, reviewer: GitHubAccount) -> bool:
        """
        :param reviewer: An account.
        :return: Whether the pull request is open and was opened by that account, or
            asks it for a review.
        """
        is_author = self.author is not None and self.author.is_same_account(
            other=reviewer
        )
        return self.is_open and (
            is_author or self.asks_for_review_of(reviewer=reviewer)
        )

    def asks_for_review_of(self, *, reviewer: GitHubAccount) -> bool:
        """
        :param reviewer: An account.
        :return: Whether the pull request is open and asks that account for a review.
        """
        return self.is_open and any(
            account.is_same_account(other=reviewer)
            for account in self.requested_reviewers or ()
        )

    @property
    def asks_somebody_for_review(self) -> bool:
        """
        Whether the pull request is open and asks any person for a review.
        """
        return self.is_open and any(
            not account.is_app for account in self.requested_reviewers or ()
        )

    @property
    def is_open(self) -> bool:
        """
        Whether the pull request is open, as a draft or out of draft.
        """
        return self.state is RestPullRequestState.OPEN

    @property
    def was_merged(self) -> bool:
        """Whether this pull request's changes actually landed - GitHub's own
        :attr:`merged_at`, its commits found in the upstream by
        :attr:`landed_upstream`, or (for an out-of-band merge GitHub never
        recorded) the manually-applied :attr:`GitHubLabel.MERGED`
        label."""
        return (
            self.merged_at is not None
            or self.landed_upstream is True
            or GitHubLabel.MERGED in self.identified_labels
        )

    @classmethod
    def parse_by_repository(
        cls,
        *,
        raw_pull_request_data: dict[str, Any],
    ) -> PullRequestsByRepository:
        """
        Parse ``pr_data.json``'s raw JSON into :class:`PullRequestRecord`\\ s.

        :param raw_pull_request_data: The parsed JSON, keyed by ``"owner/repo"``
            then by pull request number as a string - see the module docstring for the
            exact shape.
        :raises MalformedPullRequestDataError: If the data is not keyed by repository
            then by number, or any entry can't be parsed into a
            :class:`PullRequestRecord`.
        :return: The records by repository, then by number, those of a repository named
            in two letter cases together.
        """
        pull_requests_by_repository: PullRequestsByRepository = {}
        for repository_name, pull_requests in raw_pull_request_data.items():
            if not Repository.is_full_name(text=repository_name) or not isinstance(
                pull_requests, dict
            ):
                raise MalformedPullRequestDataError(
                    repository=repository_name, entry=pull_requests
                )
            records = pull_requests_by_repository.setdefault(
                Repository.parse(text=repository_name), {}
            )
            for pull_request_number, record in pull_requests.items():
                if not isinstance(record, dict):
                    raise MalformedPullRequestDataError(
                        repository=repository_name,
                        pull_request_number=pull_request_number,
                        entry=record,
                    )
                try:
                    records[pull_request_number] = PullRequestRecord.from_mapping(
                        data=record
                    )
                except (KeyError, ValueError) as error:
                    raise MalformedPullRequestDataError(
                        repository=repository_name,
                        pull_request_number=pull_request_number,
                        entry=record,
                    ) from error
        return pull_requests_by_repository


PullRequestsByRepository = dict[Repository, dict[str, PullRequestRecord]]


# %% what was read of a plan's repositories


@dataclass(frozen=True, kw_only=True)
class ForkLineage:
    """
    The repository a fork was forked from, and the default branch of each.
    """

    upstream_repository: Repository
    """
    The repository the fork was forked from.
    """

    upstream_default_branch: str
    """
    The upstream's default branch.
    """

    fork_default_branch: str
    """
    The fork's own default branch.
    """


@dataclass(kw_only=True)
class LivePullRequests:
    """
    The live state of a plan's pull requests, and why each repository holding them that
    was not read was not.
    """

    pull_requests_by_repository: PullRequestsByRepository = field(default_factory=dict)
    """
    Live pull request state for every repository that could be read.
    """

    read_failures: dict[Repository, GitHubRequestFailed] = field(default_factory=dict)
    """
    The refusal of the token's access, or of any call by the rate limit, for each
    repository whose pull requests were not read.
    """

    fork_lineages: dict[Repository, ForkLineage] = field(default_factory=dict)
    """
    The upstream of each readable repository that is a fork.
    """

    upstream_pull_requests: dict[Repository, dict[str, int]] = field(
        default_factory=dict
    )
    """
    The number of the open upstream pull request opened from each branch, by the fork
    the branch is in; empty for each of :attr:`forks_with_unread_upstream`.
    """

    forks_with_unread_upstream: set[Repository] = field(default_factory=set)
    """
    Each fork whose upstream's pull requests were not read, so an open one may be
    missing from :attr:`upstream_pull_requests`.
    """
