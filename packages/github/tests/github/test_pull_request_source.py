"""
Tests for :mod:`basstler.github.pull_request_source`: reading the live state of a plan's
pull requests from GitHub.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubResponse, GitHubRestClient
from basstler.github.comparison import ComparisonStatus
from basstler.github.constants import MergeableState
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.issue import (
    AuthoredIssue,
    ClosingReason,
    DatedIssue,
    IssueListing,
    IssueState,
)
from basstler.github.pull_request_record import (
    PullRequestField,
    PullRequestHeadKey,
)
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import (
    ForkLineage,
    PullRequestRecord,
    LiveState,
)
from basstler.github.query_documents import GraphQLDocument
from basstler.github.repository import IssueReference, PullRequestReference, Repository
from basstler.github.repository_access import (
    CommitReport,
    GitHubPath,
    GitHubRepository,
    GitHubRepositoryPath,
)
from basstler.github.rest_models import CommitAuthor
from basstler.github.states import (
    CombinedCheckState,
    RestPullRequestState,
    ReviewState,
)
from basstler.text_file import TextFile
from basstler_testing.calls_awaiting_company import CallsAwaitingCompany
from basstler_testing.constants.paths import (
    DatasetLocation,
    RecordedCommitChecks,
    RecordedRankedWorkAnswer,
)
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.github.pull_request_api import (
    api_pull_request,
    details_of,
    listing_path,
    pull_request_path,
)
from basstler_testing.github.pull_request_samples import (
    ELSEWHERE_PULL_REQUEST,
    OPEN_PULL_REQUEST,
    TRACKING_ISSUE,
    UPSTREAM_REPOSITORY,
)
from basstler_testing.github.recorded_client import RecordedGitHubClient

from .api_stand_in import CannedResponse, RecordingApiServer, RequestLine

# %% reviews not sent


@pytest.mark.parametrize(
    ("state", "body", "count"),
    [
        (ReviewState.PENDING, "", 2),
        (ReviewState.PENDING, "Good so far.", 3),
        (ReviewState.COMMENTED, "Good so far.", 0),
    ],
)
def test_github_source_counts_the_comments_of_a_review_not_sent(
    state: ReviewState, body: str, count: int
):
    """
    Its summary counts as one, and a review that was sent counts for nothing.
    """
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    reviews_path = f"/{repository.pull_request_reviews_path(number=number)}"
    comments_path = (
        f"/{repository.review_comments_path(number=number, review_identifier=5)}"
    )
    review = {
        "id": 5,
        "user": {"login": "someone"},
        "state": state.value,
        "body": body,
        "commit_id": None,
    }
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            pages={reviews_path: [[review]], comments_path: [[{}], [{}]]}
        )
    )

    assert source.unsent_comment_count(reference=OPEN_PULL_REQUEST) == count


# %% pull requests waiting for a review


def test_github_source_finds_the_pull_requests_waiting_for_an_account():
    """
    Those it opened and those that ask it, in any letter case, while they are open.
    """
    repository = OPEN_PULL_REQUEST.repository
    listed = [
        api_pull_request(
            PullRequestReference(repository=repository, number=number),
            {
                PullRequestField.STATE: state,
                PullRequestField.AUTHOR: {"login": author},
                PullRequestField.REQUESTED_REVIEWERS: reviewers,
            },
        )
        for number, state, author, reviewers in (
            (1, "open", "Me", []),
            (2, "open", "someone", [{"login": "me"}]),
            (3, "open", "someone", []),
            (4, "closed", "me", []),
        )
    ]
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={listing_path(repository): [listed]},
        ),
        reads_check_states=False,
    )

    waiting = source.waiting_for(
        reviewer=GitHubAccount(login="me"), repository=repository
    )

    assert [reference.number for reference in waiting] == [1, 2]


# %% comments sent


def test_github_source_lists_the_comments_posted_since_a_moment():
    """
    One posted earlier and only changed since is left out.
    """
    repository = OPEN_PULL_REQUEST.repository
    moment = datetime(2030, 1, 15, tzinfo=UTC)
    comments = [
        {
            "user": {"login": "someone"},
            "body": "Why?",
            "created_at": created_at,
            "pull_request_url": (
                f"https://api.github.com/{OPEN_PULL_REQUEST.repository.pull_request_path(number=OPEN_PULL_REQUEST.number)}"
            ),
        }
        for created_at in ("2030-01-10T10:00:00Z", "2030-01-20T10:00:00Z")
    ]
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={
                listing_path(repository): [[]],
                f"/{repository.written_review_comments_path(moment=moment)}": [
                    comments
                ],
            },
        )
    )

    [comment] = source.review_comments_since(repository=repository, moment=moment)

    assert comment.pull_request_number == OPEN_PULL_REQUEST.number
    assert comment.created_at > moment


def test_a_comment_is_dated_by_the_day_its_review_was_sent():
    """
    A review may be written for weeks before anybody but its author can read it.
    """
    repository = OPEN_PULL_REQUEST.repository
    number = OPEN_PULL_REQUEST.number
    moment = datetime(2030, 1, 15, tzinfo=UTC)
    sent_at = datetime(2030, 1, 20, 10, tzinfo=UTC)
    comment = {
        "user": {"login": "someone"},
        "body": "Why?",
        "created_at": "2030-01-02T10:00:00Z",
        "pull_request_url": (
            f"https://api.github.com/{repository.pull_request_path(number=number)}"
        ),
        "pull_request_review_id": 5,
    }
    review = {
        "id": 5,
        "user": {"login": "someone"},
        "state": "COMMENTED",
        "body": "",
        "commit_id": None,
        "submitted_at": sent_at.isoformat(),
    }
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={
                listing_path(repository): [[]],
                f"/{repository.written_review_comments_path(moment=moment)}": [
                    [comment]
                ],
                f"/{repository.pull_request_reviews_path(number=number)}": [[review]],
            },
        )
    )

    [read] = source.review_comments_since(repository=repository, moment=moment)

    assert read.sent_at == sent_at


def test_github_source_lists_the_comments_of_one_pull_request():
    """
    Each names the review it is part of.
    """
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    comment = {
        "user": {"login": "someone"},
        "body": "Why?",
        "created_at": "2030-01-02T10:00:00Z",
        "pull_request_url": (
            f"https://api.github.com/{repository.pull_request_path(number=number)}"
        ),
        "pull_request_review_id": 5,
    }
    path = f"/{repository.pull_request_comments_path(number=number)}"
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(pages={path: [[comment]]})
    )

    [read] = source.review_comments_of(reference=OPEN_PULL_REQUEST)

    assert (read.body, read.review_identifier, read.pull_request_number) == (
        comment["body"],
        comment["pull_request_review_id"],
        number,
    )


# %% merged pull requests


def test_github_source_counts_the_lines_somebody_wrote():
    """
    The lock file's are left out.
    """
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    path = f"/{repository.pull_request_files_path(number=number)}"
    files = [
        {"filename": "door.py", "changes": 1, "patch": "@@ -0,0 +1 @@\n+open()"},
        {"filename": "uv.lock", "changes": 80, "patch": "@@ -0,0 +1 @@\n+pinned"},
    ]
    source = GitHubPullRequestSource(client=RecordedGitHubClient(pages={path: [files]}))

    assert source.hand_written_line_count(reference=OPEN_PULL_REQUEST) == 1


def test_github_source_names_who_wrote_the_commits_of_a_pull_request():
    """
    Each name and address once.
    """
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    path = f"/{repository.pull_request_commits_path(number=number)}"
    one = CommitAuthor(name="One", email="one@example.com")
    other = CommitAuthor(name="Other", email="other@example.com")
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            pages={
                path: [
                    [
                        {"commit": {"author": {"name": by.name, "email": by.email}}}
                        for by in (one, other, one)
                    ]
                ]
            }
        )
    )

    assert source.commit_authors(reference=OPEN_PULL_REQUEST) == {one, other}


def test_github_source_lists_what_was_merged_since_a_moment():
    """
    An open pull request, a closed one and an earlier merge are left out.
    """
    repository = OPEN_PULL_REQUEST.repository
    merged_at_by_number = {
        1: "2030-01-20T10:00:00Z",
        2: "2030-01-10T10:00:00Z",
        3: None,
    }
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={f"/{repository.api_path}": details_of(repository)},
            pages={
                listing_path(repository): [
                    [
                        api_pull_request(
                            PullRequestReference(repository=repository, number=number),
                            {
                                PullRequestField.STATE: "closed",
                                PullRequestField.MERGED_AT: merged_at,
                            },
                        )
                        for number, merged_at in merged_at_by_number.items()
                    ]
                ]
            },
        )
    )

    merged = source.merged_since(
        repository=repository, moment=datetime(2030, 1, 15, tzinfo=UTC)
    )

    assert [reference.number for reference in merged] == [1]


# %% reading pull requests


def test_github_source_answers_a_listed_pull_request_from_the_listing():
    """
    Github source answers a listed pull request from the listing.
    """
    listed = api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True})
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={listing_path(OPEN_PULL_REQUEST.repository): [[listed]]},
        )
    )
    record = source.pull_request(reference=OPEN_PULL_REQUEST)
    assert record == PullRequestRecord.from_api(api_record=listed)


def test_github_source_reads_an_unlisted_pull_request_on_its_own():
    """
    Github source reads an unlisted pull request on its own.
    """
    unlisted = api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True})
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                **details_of(OPEN_PULL_REQUEST.repository),
                pull_request_path(OPEN_PULL_REQUEST): unlisted,
            },
            pages={listing_path(OPEN_PULL_REQUEST.repository): [[]]},
        )
    )
    record = source.pull_request(reference=OPEN_PULL_REQUEST)
    assert record == PullRequestRecord.from_api(api_record=unlisted)


def test_github_source_listing_no_pull_requests_reads_each_on_its_own():
    """
    A source that lists no repository reads only the pull request asked for.
    """
    single = api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True})
    client = RecordedGitHubClient(
        responses={
            **details_of(OPEN_PULL_REQUEST.repository),
            pull_request_path(OPEN_PULL_REQUEST): single,
        },
    )
    source = GitHubPullRequestSource(client=client, lists_pull_requests=False)

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert (record, listing_path(OPEN_PULL_REQUEST.repository) in client.reads) == (
        PullRequestRecord.from_api(api_record=single),
        False,
    )


def test_github_source_answers_none_for_a_pull_request_that_does_not_exist():
    """
    Github source answers none for a pull request that does not exist.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(ELSEWHERE_PULL_REQUEST.repository),
            pages={listing_path(ELSEWHERE_PULL_REQUEST.repository): [[]]},
        )
    )
    assert source.pull_request(reference=ELSEWHERE_PULL_REQUEST) is None


def commit_report_path(report: CommitReport) -> str:
    """
    :param report: Which listing reported against :attr:`SiteSampleText.HEAD_COMMIT`
        to read.
    :return: The path it is listed from.
    """
    return (
        f"/{OPEN_PULL_REQUEST.repository.api_path}{GitHubRepositoryPath.COMMITS}/"
        f"{SiteSampleText.HEAD_COMMIT}/{report}?per_page={GitHubRepository.page_size}"
    )


def api_pull_request_at_head(state: RestPullRequestState) -> dict[str, Any]:
    """
    :param state: Whether the pull request is open or closed.
    :return: The open pull request of the first plan, in that state, with its head at
        :attr:`SiteSampleText.HEAD_COMMIT`.
    """
    return api_pull_request(
        OPEN_PULL_REQUEST,
        {
            PullRequestField.STATE: state.value,
            PullRequestField.HEAD: {
                PullRequestHeadKey.COMMIT: SiteSampleText.HEAD_COMMIT.value
            },
        },
    )


def test_github_source_reads_the_checks_of_an_open_pull_request():
    """
    Github source reads the checks of an open pull request.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request_at_head(RestPullRequestState.OPEN)]
                ],
                commit_report_path(CommitReport.CHECK_RUNS): [
                    json.loads(
                        RecordedCommitChecks.ONE_CHECK_RUN_FAILING.value.read_text(
                            encoding="utf-8"
                        )
                    )
                ],
                commit_report_path(CommitReport.STATUS): [
                    json.loads(
                        RecordedCommitChecks.NO_STATUSES.value.read_text(
                            encoding="utf-8"
                        )
                    )
                ],
            },
        )
    )
    assert (
        source.pull_request(reference=OPEN_PULL_REQUEST).check_state
        is CombinedCheckState.FAILURE
    )


def test_github_source_leaves_the_checks_of_a_closed_pull_request_unread():
    """
    Github source leaves the checks of a closed pull request unread.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request_at_head(RestPullRequestState.CLOSED)]
                ]
            },
        )
    )
    assert source.pull_request(reference=OPEN_PULL_REQUEST).check_state is None


def test_github_source_reading_no_check_states_leaves_an_open_pull_requests_unread():
    """
    Github source reading no check states leaves an open pull requests unread.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request_at_head(RestPullRequestState.OPEN)]
                ]
            },
        ),
        reads_check_states=False,
    )
    assert source.pull_request(reference=OPEN_PULL_REQUEST).check_state is None


# %% reading mergeable states


@dataclass(kw_only=True)
class ChangingGitHubClient(RecordedGitHubClient):
    """
    Answers the first read of some paths with something else than every later one.
    """

    first_responses: dict[str, Any] = field(default_factory=dict)
    """
    What those are answered with, by their path; taken out once used.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        """
        :meth:`RecordedGitHubClient.attempt_get`, the first answer leading.
        """
        if path in self.first_responses:
            return GitHubResponse(body=self.first_responses.pop(path))
        return super().attempt_get(path=path)


def a_source_reading_mergeable_states(
    listed: dict[str, Any],
    own_read: dict[str, Any],
    reads_mergeable_states: bool = True,
) -> GitHubPullRequestSource:
    """
    :param listed: The pull request as the repository's listing gives it.
    :param own_read: The pull request as reading it on its own gives it.
    :param reads_mergeable_states: Whether the source reads mergeable states.
    :return: A source that reads no check states.
    """
    return GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                **details_of(OPEN_PULL_REQUEST.repository),
                pull_request_path(OPEN_PULL_REQUEST): own_read,
            },
            pages={listing_path(OPEN_PULL_REQUEST.repository): [[listed]]},
        ),
        reads_check_states=False,
        reads_mergeable_states=reads_mergeable_states,
    )


@pytest.mark.parametrize("mergeable_state", list(MergeableState))
def test_github_source_reads_the_mergeable_state_of_an_open_pull_request_on_its_own(
    mergeable_state: MergeableState,
):
    """
    Github source reads the mergeable state of an open pull request on its own.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST, {PullRequestField.MERGEABLE_STATE: mergeable_state.value}
        ),
    )
    assert (
        source.pull_request(reference=OPEN_PULL_REQUEST).mergeable_state
        is mergeable_state
    )


def test_github_source_asks_again_once_all_are_read_where_github_did_not_know_yet():
    """
    GitHub answers so while it finds out, which the first read makes it do.
    """
    conflicting = api_pull_request(
        OPEN_PULL_REQUEST,
        {PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY.value},
    )
    client = ChangingGitHubClient(
        responses={
            **details_of(OPEN_PULL_REQUEST.repository),
            pull_request_path(OPEN_PULL_REQUEST): conflicting,
        },
        pages={
            listing_path(OPEN_PULL_REQUEST.repository): [
                [api_pull_request(OPEN_PULL_REQUEST)]
            ]
        },
        first_responses={
            pull_request_path(OPEN_PULL_REQUEST): api_pull_request(
                OPEN_PULL_REQUEST,
                {PullRequestField.MERGEABLE_STATE: MergeableState.UNKNOWN.value},
            )
        },
    )
    source = GitHubPullRequestSource(
        client=client, reads_check_states=False, reads_mergeable_states=True
    )

    for _ in source.read_together(references=[OPEN_PULL_REQUEST]):
        assert client.first_responses == {}

    record = source.pull_request(reference=OPEN_PULL_REQUEST)
    assert record.mergeable_state is MergeableState.DIRTY


def test_github_source_reading_no_mergeable_states_leaves_them_unread():
    """
    Github source reading no mergeable states leaves them unread.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST, {PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY}
        ),
        reads_mergeable_states=False,
    )
    assert source.pull_request(reference=OPEN_PULL_REQUEST).mergeable_state is None


@pytest.mark.parametrize(
    "overrides",
    [
        {PullRequestField.STATE: RestPullRequestState.CLOSED.value},
        {PullRequestField.DRAFT: True},
    ],
)
def test_github_source_leaves_the_mergeable_state_of_a_closed_or_draft_pull_request_unread(
    overrides: dict[PullRequestField, Any],
):
    """
    Github source leaves the mergeable state of a closed or draft pull request unread.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST, overrides),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST, {PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY}
        ),
    )
    assert source.pull_request(reference=OPEN_PULL_REQUEST).mergeable_state is None


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (RestPullRequestState.OPEN, MergeableState.DIRTY),
        (RestPullRequestState.CLOSED, None),
    ],
)
def test_github_source_reads_the_mergeable_state_of_an_open_draft_when_asked_to(
    state: RestPullRequestState, expected: MergeableState | None
):
    """
    A closed one has none that matters.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(
            OPEN_PULL_REQUEST,
            {PullRequestField.STATE: state.value, PullRequestField.DRAFT: True},
        ),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST, {PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY}
        ),
    )
    source.reads_draft_mergeable_states = True

    assert source.pull_request(reference=OPEN_PULL_REQUEST).mergeable_state is expected


def test_github_source_reads_the_changed_lines_of_an_open_pull_request_on_its_own():
    """
    A listing leaves additions and deletions out, so the pull request is read alone.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST,
            {PullRequestField.ADDITIONS: 120, PullRequestField.DELETIONS: 30},
        ),
        reads_mergeable_states=False,
    )
    source.reads_changed_line_counts = True

    assert (
        source.pull_request(reference=OPEN_PULL_REQUEST).changed_line_count == 120 + 30
    )


def test_github_source_reads_a_pull_request_on_its_own_once_for_both_of_its_reads():
    """
    The mergeable state and the changed lines come from one request.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST,
            {
                PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY.value,
                PullRequestField.ADDITIONS: 1,
                PullRequestField.DELETIONS: 1,
            },
        ),
    )
    source.reads_changed_line_counts = True

    source.pull_request(reference=OPEN_PULL_REQUEST)

    assert source.client.reads.count(pull_request_path(OPEN_PULL_REQUEST)) == 1


def test_github_source_reads_pull_requests_asked_for_together_side_by_side():
    """
    Each is answered only while the other waits too, and is not read again when asked
    for.
    """
    repository = OPEN_PULL_REQUEST.repository
    references = [
        PullRequestReference(repository=repository, number=number) for number in (1, 2)
    ]
    api_records = {
        reference: api_pull_request(
            reference,
            {
                PullRequestField.MERGEABLE_STATE: MergeableState.DIRTY.value,
                PullRequestField.ADDITIONS: 1,
                PullRequestField.DELETIONS: 1,
            },
        )
        for reference in references
    }
    company = CallsAwaitingCompany(expected_count=2)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                **details_of(repository),
                **{
                    pull_request_path(reference): api_record
                    for reference, api_record in api_records.items()
                },
            },
            pages={listing_path(repository): [list(api_records.values())]},
            company_by_path={
                pull_request_path(reference): company for reference in references
            },
        ),
        reads_check_states=False,
        reads_changed_line_counts=True,
    )

    read = tuple(source.read_together(references=references))
    reads_before_asking = tuple(source.client.reads)
    records = [source.pull_request(reference=reference) for reference in references]

    assert read == tuple(references)
    assert records == [
        PullRequestRecord.from_api(api_record=api_records[reference])
        for reference in references
    ]
    assert tuple(source.client.reads) == reads_before_asking


def test_github_source_reads_nothing_together_of_a_repository_it_cannot_read():
    """
    Why it cannot be read is kept for whoever asks.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(refusal=HTTPStatus.FORBIDDEN)
    )

    read = tuple(source.read_together(references=[OPEN_PULL_REQUEST]))

    assert read == (OPEN_PULL_REQUEST,)
    assert source.pull_request(reference=OPEN_PULL_REQUEST) is None
    failure = source.read_failure_of(repository=OPEN_PULL_REQUEST.repository)
    assert failure.status == HTTPStatus.FORBIDDEN


def test_github_source_reading_no_changed_lines_leaves_them_unread():
    """
    Reading changed lines is off unless asked for.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST),
        own_read=api_pull_request(
            OPEN_PULL_REQUEST,
            {PullRequestField.ADDITIONS: 120, PullRequestField.DELETIONS: 30},
        ),
    )

    assert source.pull_request(reference=OPEN_PULL_REQUEST).changed_line_count is None


# %% reading unresolved review threads


def recorded_answer(answer: RecordedRankedWorkAnswer) -> Any:
    """
    :param answer: One of GitHub's recorded answers.
    :return: It, parsed.
    """
    return json.loads(TextFile(path=answer.value).read())


def a_source_reading_review_threads(
    reference: PullRequestReference, answers: list[RecordedRankedWorkAnswer]
) -> GitHubPullRequestSource:
    """
    :param reference: An open pull request the repository's listing gives.
    :param answers: What GitHub answers the listings of review threads with, in order.
    :return: A source that reads review threads and no check states.
    """
    return GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(reference.repository),
            pages={listing_path(reference.repository): [[api_pull_request(reference)]]},
            write_answers=[recorded_answer(answer) for answer in answers],
        ),
        reads_check_states=False,
        reads_review_threads=True,
    )


@pytest.mark.parametrize(
    ("number", "unresolved_count", "review_count"),
    [(11, 2, 3), (12, 0, 0)],
    ids=[
        "two of three threads open and three reviews on the first page",
        "no thread open and no review on the last page",
    ],
)
def test_github_source_counts_the_reviews_and_unresolved_threads_of_each_open_pull_request(
    number: int, unresolved_count: int, review_count: int
):
    """
    The numbers, thread states and review counts are those of the two recorded pages.
    """
    reference = PullRequestReference(
        repository=OPEN_PULL_REQUEST.repository, number=number
    )
    source = a_source_reading_review_threads(
        reference,
        [
            RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_FIRST_PAGE,
            RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_LAST_PAGE,
        ],
    )

    record = source.pull_request(reference=reference)

    assert record.unresolved_review_thread_count == unresolved_count
    assert record.review_count == review_count


@pytest.mark.parametrize(
    ("number", "unresolved_count"),
    [(13, None), (14, 1)],
    ids=["every thread read is resolved", "a thread read is unresolved"],
)
def test_github_source_never_counts_zero_unresolved_threads_while_more_follow(
    number: int, unresolved_count: int | None
):
    """
    A thread that was not read may be unresolved, so a count of zero would be a guess.
    """
    reference = PullRequestReference(
        repository=OPEN_PULL_REQUEST.repository, number=number
    )
    source = a_source_reading_review_threads(
        reference, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_BEYOND_ONE_PAGE]
    )

    record = source.pull_request(reference=reference)

    assert record.unresolved_review_thread_count == unresolved_count


def test_the_listing_of_review_threads_asks_whether_more_follow():
    """
    Without the answer to it, a hundred resolved threads would look like all of them.
    """
    _, _, asked_of_threads = GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read().partition(
        "reviewThreads"
    )

    assert "hasNextPage" in asked_of_threads


def test_github_source_leaves_a_thread_not_submitted_uncounted():
    """
    Only its author can read it, so nobody is asked for an answer yet.
    """
    reference = PullRequestReference(repository=OPEN_PULL_REQUEST.repository, number=15)
    source = a_source_reading_review_threads(
        reference, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_WITH_A_DRAFT]
    )

    record = source.pull_request(reference=reference)

    assert record.unresolved_review_thread_count == 1


def test_the_listing_of_review_threads_counts_every_review_but_a_pending_one():
    """
    GitHub counts a pending review of the reader's own unless the states leave it out.
    """
    _, _, from_the_states = GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read().partition(
        "reviews(states: ["
    )
    states, _, _ = from_the_states.partition("]")

    assert {
        ReviewState.from_github_name(spelling=state) for state in states.split(", ")
    } == set(ReviewState) - {ReviewState.PENDING}


def test_the_listing_of_review_threads_asks_which_are_not_submitted():
    """
    Without the answer to it, a draft would read as a thread everyone can see.
    """
    _, _, asked_of_comments = (
        GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read().partition("comments(")
    )

    assert "state" in asked_of_comments.split()


def test_github_source_leaves_review_threads_unread_when_their_listing_is_refused(
    caplog: pytest.LogCaptureFixture,
):
    """
    A refused listing is reported, naming the repository, and no count is made up.
    """
    source = a_source_reading_review_threads(
        OPEN_PULL_REQUEST, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_REFUSED]
    )

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.unresolved_review_thread_count is None
    assert record.review_count is None
    assert str(OPEN_PULL_REQUEST.repository) in caplog.text


def test_github_source_reads_the_threads_of_one_pull_request_when_their_listing_is_refused():
    """
    A session's proxy refuses the listing and answers each pull request on its own.
    """
    source = a_source_reading_review_threads(
        OPEN_PULL_REQUEST, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_REFUSED]
    )
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    is_resolved_by_thread = [False, True, False]
    source.client.responses = {
        **source.client.responses,
        f"/{repository.review_threads_path(number=number)}": [
            {
                "resolved": is_resolved,
                "outdated": False,
                "path": "shelf.py",
                "line": 3,
                "comment_ids": [1, 2],
            }
            for is_resolved in is_resolved_by_thread
        ],
    }

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.unresolved_review_thread_count == is_resolved_by_thread.count(False)
    assert record.review_count is None


@pytest.mark.parametrize(
    ("number", "openings"),
    [(16, (102,)), (17, None)],
    ids=["every thread is read", "more threads follow"],
)
def test_github_source_names_the_comment_that_began_each_open_thread(
    number: int, openings: tuple[int, ...] | None
):
    """
    Only when it knows every one.
    """
    reference = PullRequestReference(
        repository=OPEN_PULL_REQUEST.repository, number=number
    )
    source = a_source_reading_review_threads(
        reference, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_NAMING_COMMENTS]
    )

    record = source.pull_request(reference=reference)

    assert record.unresolved_thread_openings == openings


def test_the_listing_of_review_threads_asks_which_comment_began_each():
    """
    Without the answer to it, nobody knows who answered last.
    """
    _, _, asked_of_comments = (
        GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read().partition("comments(")
    )

    assert "databaseId" in asked_of_comments.split()


def test_github_source_names_the_first_comment_of_threads_read_one_by_one():
    """
    As the listing does where it is not refused.
    """
    source = a_source_reading_review_threads(
        OPEN_PULL_REQUEST, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_REFUSED]
    )
    repository, number = OPEN_PULL_REQUEST.repository, OPEN_PULL_REQUEST.number
    source.client.responses = {
        **source.client.responses,
        f"/{repository.review_threads_path(number=number)}": [
            {
                "resolved": is_resolved,
                "outdated": False,
                "path": "shelf.py",
                "line": 3,
                "comment_ids": identifiers,
            }
            for is_resolved, identifiers in ((False, [1, 2]), (True, [3]), (False, [4]))
        ],
    }

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.unresolved_thread_openings == (1, 4)


def test_github_source_reading_no_review_threads_sends_no_listing():
    """
    Reading review threads is off unless asked for.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request(OPEN_PULL_REQUEST)]
                ]
            },
        ),
        reads_check_states=False,
    )

    source.pull_request(reference=OPEN_PULL_REQUEST)

    assert source.client.writes == []


# %% reading open issues and the account


def issue_listing_path(repository: Repository) -> str:
    """
    :param repository: The repository whose open issues are listed.
    :return: The path they are listed from.
    """
    return f"/{repository.issue_listing_path(query=IssueListing().query)}"


def test_github_source_lists_the_open_issues_that_are_no_pull_requests():
    """
    Of the recorded issues, #31 to #34 are issues and #35 is a pull request.
    """
    repository = OPEN_PULL_REQUEST.repository
    listed = recorded_answer(RecordedRankedWorkAnswer.OPEN_ISSUES)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={issue_listing_path(repository): [listed]},
        )
    )

    issues = source.open_issues(repository=repository)

    assert issues == [AuthoredIssue.from_json(data=entry) for entry in listed[:4]]


def test_github_source_lists_no_issues_of_a_repository_that_refuses_the_listing(
    caplog: pytest.LogCaptureFixture,
):
    """
    A repository with its issues turned off answers the listing with a refusal.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository), refusal=HTTPStatus.GONE
        )
    )

    assert source.open_issues(repository=repository) == []
    assert str(repository) in caplog.text


@pytest.mark.parametrize(
    ("refusal", "is_kept"), [(HTTPStatus.GONE, False), (HTTPStatus.FORBIDDEN, True)]
)
def test_github_source_keeps_why_issues_could_not_be_listed(
    refusal: HTTPStatus, is_kept: bool
):
    """
    Issues turned off are no refusal, as there are none.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(responses=details_of(repository), refusal=refusal)
    )

    source.open_issues_opened_by(
        author=GitHubAccount(login="bakery-client"), repository=repository
    )

    assert (source.issue_refusal_of(repository=repository) is not None) == is_kept


def test_github_source_lists_every_issue_and_pull_request_with_its_dates():
    """
    Of the recorded ones only #44 is a pull request closed without merging.
    """
    repository = OPEN_PULL_REQUEST.repository
    listed = recorded_answer(RecordedRankedWorkAnswer.EVERY_ISSUE)
    listing = IssueListing(state=IssueState.ALL)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={f"/{repository.issue_listing_path(query=listing.query)}": [listed]},
        )
    )

    issues = source.every_issue(repository=repository)

    assert issues == [DatedIssue.from_json(data=entry) for entry in listed]
    assert [
        issue.number for issue in issues if issue.is_pull_request_closed_unmerged
    ] == [44]
    assert [issue.number for issue in issues if issue.is_open_pull_request] == [43]
    assert [issue.number for issue in issues if issue.is_draft] == [43]


def test_github_source_lists_the_open_issues_one_account_opened_with_one_read():
    """
    GitHub picks them, so a listing that fits one page is asked for once.
    """
    repository = OPEN_PULL_REQUEST.repository
    listed = recorded_answer(RecordedRankedWorkAnswer.EVERY_ISSUE)[:1]
    path = f"/{repository.issues_path}?creator=bakery-client&state=open&per_page=100"
    client = RecordedGitHubClient(
        responses=details_of(repository), pages={path: [listed]}
    )

    issues = GitHubPullRequestSource(client=client).open_issues_opened_by(
        author=GitHubAccount(login="bakery-client"), repository=repository
    )

    assert issues == [DatedIssue.from_json(data=entry) for entry in listed]
    assert client.reads.count(path) == 1


def test_github_source_reads_one_issue_on_its_own():
    """
    And knows none of a number the repository does not have.
    """
    repository = OPEN_PULL_REQUEST.repository
    [entry, *_] = recorded_answer(RecordedRankedWorkAnswer.EVERY_ISSUE)
    known, unknown = (
        IssueReference(repository=repository, number=number)
        for number in (entry["number"], 999)
    )
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                f"/{repository.issue_path(number=known.number)}": entry,
            }
        )
    )

    assert source.issue(reference=known) == DatedIssue.from_json(data=entry)
    assert source.issue(reference=unknown) is None


@pytest.mark.parametrize(
    ("reason", "was_dropped"),
    [
        (None, False),
        (ClosingReason.COMPLETED, False),
        (ClosingReason.NOT_PLANNED, True),
        (ClosingReason.DUPLICATE, True),
        (ClosingReason.REOPENED, False),
    ],
)
def test_an_issue_closed_without_being_done_was_dropped(
    reason: ClosingReason | None, was_dropped: bool
):
    """
    GitHub names no reason for one closed long ago, which counts as done.
    """
    issue = next(
        entry
        for entry in recorded_answer(RecordedRankedWorkAnswer.EVERY_ISSUE)
        if entry.get("pull_request") is None
    )

    read = DatedIssue.from_json(data={**issue, "state_reason": reason})

    assert (read.closing_reason, read.was_dropped) == (reason, was_dropped)


def test_github_source_reads_the_account_it_reads_github_with():
    """
    The account is the recorded one.
    """
    account = recorded_answer(RecordedRankedWorkAnswer.AUTHENTICATED_ACCOUNT)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={str(GitHubPath.AUTHENTICATED_USER): account}
        )
    )

    assert source.account() == GitHubAccount.from_json(data=account)


def test_github_source_reads_no_account_when_github_names_none(
    caplog: pytest.LogCaptureFixture,
):
    """
    An Actions token is refused the account, which is reported.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient())

    assert source.account() is None
    assert "which account" in caplog.text


# %% reading issue urls


def test_github_source_reads_an_issue_url():
    """
    An issue's web address is read from the issue itself.
    """
    issue_url = UPSTREAM_REPOSITORY.issue_url(number=TRACKING_ISSUE)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                **details_of(UPSTREAM_REPOSITORY),
                f"/{UPSTREAM_REPOSITORY.api_path}/issues/{TRACKING_ISSUE}": {
                    PullRequestField.HTML_URL.key: issue_url
                },
            }
        )
    )
    assert (
        source.issue_url(repository=UPSTREAM_REPOSITORY, number=TRACKING_ISSUE)
        == issue_url
    )


@pytest.mark.parametrize(
    "status",
    [HTTPStatus.NOT_FOUND, HTTPStatus.GONE, HTTPStatus.MOVED_PERMANENTLY],
    ids=["never opened", "deleted", "transferred"],
)
def test_github_source_answers_no_url_for_an_issue_its_repository_does_not_have(
    status: HTTPStatus,
):
    """
    A repository that can be read answers each of these for a number it has no issue at.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(UPSTREAM_REPOSITORY), refusal=status
        )
    )
    assert (
        source.issue_url(repository=UPSTREAM_REPOSITORY, number=TRACKING_ISSUE) is None
    )


def test_github_source_reraises_a_refusal_other_than_not_found():
    """
    A refused issue read is raised with the status GitHub refused it with.
    """
    with pytest.raises(GitHubRequestFailed) as refused:
        GitHubPullRequestSource(
            client=RecordedGitHubClient(
                responses=details_of(UPSTREAM_REPOSITORY), refusal=HTTPStatus.FORBIDDEN
            )
        ).issue_url(repository=UPSTREAM_REPOSITORY, number=TRACKING_ISSUE)
    assert refused.value.status == HTTPStatus.FORBIDDEN


# %% a repository the source cannot read


def test_github_source_answers_none_for_a_pull_request_on_a_repository_it_cannot_read():
    """
    Github source answers none for a pull request on a repository it cannot read.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient())
    assert source.pull_request(reference=ELSEWHERE_PULL_REQUEST) is None


@pytest.mark.parametrize(
    "status", [HTTPStatus.UNAUTHORIZED, HTTPStatus.INTERNAL_SERVER_ERROR]
)
def test_github_source_raises_a_failure_that_is_not_a_refused_repository(
    status: HTTPStatus,
):
    """
    A failure other than a refused repository is raised, not kept as unreadable.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient(refusal=status))
    with pytest.raises(GitHubRequestFailed) as failed:
        source.read_failure_of(repository=UPSTREAM_REPOSITORY)
    assert failed.value.status == status


def test_github_source_keeps_why_a_repository_cannot_be_read():
    """
    An unreadable repository keeps the status its read was refused with.
    """
    client = RecordedGitHubClient(refusal=HTTPStatus.FORBIDDEN)
    failure = GitHubPullRequestSource(client=client).read_failure_of(
        repository=UPSTREAM_REPOSITORY
    )
    assert failure.status == client.refusal


def test_github_source_reports_a_repository_it_cannot_read(
    capsys: pytest.CaptureFixture,
):
    """
    An unreadable repository is reported on standard error.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient())
    failure = source.read_failure_of(repository=UPSTREAM_REPOSITORY)
    assert failure.error_message() in capsys.readouterr().err


@pytest.mark.parametrize("status", [HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS])
def test_a_repository_met_by_the_rate_limit_is_not_checked_rather_than_unreadable(
    status: HTTPStatus,
):
    """
    The limit says nothing about whether the repository can be read.
    """
    details = RequestLine.get(target=f"/{ELSEWHERE_PULL_REQUEST.repository.api_path}")
    server = RecordingApiServer(
        responses={str(details): CannedResponse.rate_limited(status=status, headers={})}
    )

    with server.serving():
        live_pull_requests = GitHubPullRequestSource(
            client=GitHubRestClient(token="token", api_root=server.root)
        ).live_pull_requests_of(references=[ELSEWHERE_PULL_REQUEST])

    assert (
        LiveState.classify(
            pull_request_number=ELSEWHERE_PULL_REQUEST.number,
            repository=ELSEWHERE_PULL_REQUEST.repository,
            live_pull_requests=live_pull_requests,
        )
        is LiveState.NOT_CHECKED
    )


def test_github_source_answers_no_issue_url_on_a_repository_it_cannot_read():
    """
    No issue address is answered on a repository the source cannot read.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(refusal=HTTPStatus.FORBIDDEN)
    )
    assert (
        source.issue_url(repository=UPSTREAM_REPOSITORY, number=TRACKING_ISSUE) is None
    )


# %% whether an open pull request's commits are already in the upstream


def landing_source(
    answers: dict[str, Any], state: RestPullRequestState = RestPullRequestState.OPEN
) -> GitHubPullRequestSource:
    """
    :param answers: What GitHub answers each comparison read with, by its path.
    :param state: Whether the pull request is open or closed.
    :return: A source over the first plan's repository as a fork, whose one pull request
        is at :attr:`SiteSampleText.HEAD_COMMIT` and based on ``main``.
    """
    fork = json.loads(DatasetLocation.REPOSITORY_FORK.read_text(encoding="utf-8"))
    return GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={f"/{UPSTREAM_REPOSITORY.api_path}": fork, **answers},
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request_at_head(state)]
                ],
            },
        ),
        reads_check_states=False,
    )


def comparison_path(base: str) -> str:
    """
    :param base: What the head is compared with: a branch, or ``owner:branch``.
    :return: The path the comparison of that with the pull request's head is read from.
    """
    return (
        f"/{OPEN_PULL_REQUEST.repository.compare_path(base=base)}"
        f"...{SiteSampleText.HEAD_COMMIT}"
    )


def upstream_base() -> str:
    """
    :return: The fork's upstream default branch, as a comparison names it.
    """
    parent = json.loads(DatasetLocation.REPOSITORY_FORK.read_text(encoding="utf-8"))[
        "parent"
    ]
    owner = Repository.parse(text=parent["full_name"]).owner
    return f"{owner}:{parent['default_branch']}"


def a_comparison(status: ComparisonStatus, ahead_by: int, behind_by: int = 0) -> dict:
    """
    :param status: How the head relates to what it is compared with.
    :param ahead_by: How many commits the head has that the base lacks.
    :param behind_by: How many commits the base has that the head lacks.
    :return: The comparison as GitHub answers it.
    """
    return {"status": status.value, "ahead_by": ahead_by, "behind_by": behind_by}


def test_a_pull_request_whose_commits_are_in_the_upstream_is_read_as_landed():
    """
    A pull request whose commits are in the upstream is read as landed.
    """
    source = landing_source(
        {
            comparison_path(upstream_base()): a_comparison(
                ComparisonStatus.BEHIND, ahead_by=0, behind_by=5
            ),
            comparison_path("main"): a_comparison(ComparisonStatus.AHEAD, ahead_by=2),
        }
    )

    assert source.pull_request(reference=OPEN_PULL_REQUEST).landed_upstream is True


def test_a_pull_request_with_commits_the_upstream_lacks_is_read_as_not_landed():
    """
    A pull request with commits the upstream lacks is read as not landed.
    """
    source = landing_source(
        {
            comparison_path(upstream_base()): a_comparison(
                ComparisonStatus.DIVERGED, ahead_by=1, behind_by=5
            )
        }
    )

    assert source.pull_request(reference=OPEN_PULL_REQUEST).landed_upstream is False


def test_a_pull_request_with_no_commits_beyond_its_own_base_is_read_as_not_landed():
    """
    A pull request with no commits beyond its own base is read as not landed.
    """
    source = landing_source(
        {
            comparison_path(upstream_base()): a_comparison(
                ComparisonStatus.IDENTICAL, ahead_by=0
            ),
            comparison_path("main"): a_comparison(
                ComparisonStatus.IDENTICAL, ahead_by=0
            ),
        }
    )

    assert source.pull_request(reference=OPEN_PULL_REQUEST).landed_upstream is False


def test_a_comparison_that_cannot_be_read_leaves_the_pull_request_unread_and_says_so(
    capsys: pytest.CaptureFixture[str],
):
    """
    A comparison that cannot be read leaves the pull request unread and says so.
    """
    source = landing_source({})

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.landed_upstream is None
    assert comparison_path(upstream_base()) in capsys.readouterr().err


def test_a_closed_pull_request_is_not_compared():
    """
    A closed pull request is not compared.
    """
    source = landing_source({}, RestPullRequestState.CLOSED)

    assert source.pull_request(reference=OPEN_PULL_REQUEST).landed_upstream is None


def test_a_pull_request_of_a_repository_that_is_not_a_fork_is_not_compared():
    """
    A pull request on a repository that is no fork has no upstream to be compared with.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(OPEN_PULL_REQUEST.repository),
            pages={
                listing_path(OPEN_PULL_REQUEST.repository): [
                    [api_pull_request_at_head(RestPullRequestState.OPEN)]
                ],
            },
        ),
        reads_check_states=False,
    )

    assert source.pull_request(reference=OPEN_PULL_REQUEST).landed_upstream is None


# %% reading a fork's upstream


def test_github_source_reads_the_upstream_of_a_fork():
    """
    A fork's upstream and both default branches are read from its details.
    """
    fork = json.loads(DatasetLocation.REPOSITORY_FORK.read_text(encoding="utf-8"))
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={f"/{UPSTREAM_REPOSITORY.api_path}": fork}
        )
    )
    assert source.fork_lineage_of(repository=UPSTREAM_REPOSITORY) == ForkLineage(
        upstream_repository=Repository.parse(text=fork["parent"]["full_name"]),
        upstream_default_branch=fork["parent"]["default_branch"],
        fork_default_branch=fork["default_branch"],
    )


def test_github_source_finds_no_upstream_for_a_repository_that_is_not_a_fork():
    """
    A repository that is no fork has no upstream.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(responses=details_of(UPSTREAM_REPOSITORY))
    )
    assert source.fork_lineage_of(repository=UPSTREAM_REPOSITORY) is None
