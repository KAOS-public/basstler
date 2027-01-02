"""
Tests for :mod:`basstler.github.pull_request_source`: reading the live state of a plan's
pull requests from GitHub.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from enum import Enum
from http import HTTPStatus
from typing import Any

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubRestClient
from basstler.github.comparison import ComparisonStatus
from basstler.github.constants import MergeableState
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.issue import AuthoredIssue, IssueListing
from basstler.github.pull_request_record import (
    PullRequestField,
    PullRequestHeadKey,
)
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    RepositoryListing,
)
from basstler.github.pull_request_state import (
    ChangedLineCounts,
    ForkLineage,
    PullRequestRecord,
    LiveState,
)
from basstler.github.query_documents import GraphQLDocument
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import (
    CommitReport,
    GitHubPath,
    GitHubRepository,
    GitHubRepositoryPath,
)
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.review_models import Author
from basstler.github.states import (
    CombinedCheckState,
    RestPullRequestState,
    ReviewState,
)
from basstler.text_file import TextFile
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
    MERGED_PULL_REQUEST,
    OPEN_PULL_REQUEST,
    TRACKING_ISSUE,
    UPSTREAM_REPOSITORY,
)
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .api_stand_in import CannedResponse, RecordingApiServer, RequestLine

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


def test_github_source_leaves_changed_lines_it_may_not_read_unknown(
    caplog: pytest.LogCaptureFixture,
):
    """
    The draft is listed, and its read on its own is refused as over the rate limit is.
    """
    repository = OPEN_PULL_REQUEST.repository
    draft = api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True})
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={listing_path(repository): [[draft]]},
            refusal=HTTPStatus.FORBIDDEN,
        ),
        reads_check_states=False,
        reads_mergeable_states=True,
        reads_changed_line_counts=True,
    )

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.changed_line_count is None
    assert str(OPEN_PULL_REQUEST) in caplog.text


@pytest.mark.parametrize(
    "own_read",
    [None, [], {}, {PullRequestField.ADDITIONS.key: "many"}],
    ids=["null", "a list", "no field", "a text for a number"],
)
def test_github_source_leaves_changed_lines_of_an_odd_answer_unknown(
    own_read: Any, caplog: pytest.LogCaptureFixture
):
    """
    Nothing but the line count of a draft is read out of its read on its own.
    """
    source = a_source_reading_mergeable_states(
        listed=api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.DRAFT: True}),
        own_read=own_read,
    )
    source.reads_changed_line_counts = True

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert record.changed_line_count is None
    assert str(OPEN_PULL_REQUEST) in caplog.text


# %% reading what was merged in a period


class MergePeriod(Enum):
    """
    The period merged work is read over.
    """

    START = datetime(2027, 1, 4, tzinfo=UTC)
    """
    The moment it is read from.
    """


def merged_pull_request(
    reference: PullRequestReference, merged_at: datetime
) -> dict[str, Any]:
    """
    :param reference: The pull request to describe.
    :param merged_at: When it was merged.
    :return: It as the pulls API describes it once merged.
    """
    return api_pull_request(
        reference,
        {
            PullRequestField.STATE: RestPullRequestState.CLOSED.value,
            PullRequestField.MERGED_AT: merged_at.isoformat(),
        },
    )


def a_source_listing(*listed: dict[str, Any]) -> GitHubPullRequestSource:
    """
    :param listed: The pull requests of :data:`UPSTREAM_REPOSITORY`.
    :return: A source that reads them from the repository's listing.
    """
    return GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(UPSTREAM_REPOSITORY),
            pages={listing_path(UPSTREAM_REPOSITORY): [list(listed)]},
        )
    )


@pytest.mark.parametrize(
    ("since_the_start", "is_read"),
    [(timedelta(seconds=-1), False), (timedelta(), True), (timedelta(days=2), True)],
    ids=["a second before", "at the moment", "two days later"],
)
def test_github_source_reads_the_pull_requests_merged_from_a_moment_on(
    since_the_start: timedelta, is_read: bool
):
    """
    A merge at the moment itself counts.
    """
    merged = merged_pull_request(
        MERGED_PULL_REQUEST, MergePeriod.START.value + since_the_start
    )
    source = a_source_listing(merged)

    read = source.merged_since(
        repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
    )

    expected = {MERGED_PULL_REQUEST: PullRequestRecord.from_api(api_record=merged)}
    assert read == (expected if is_read else {})


@pytest.mark.parametrize(
    "state", [RestPullRequestState.OPEN, RestPullRequestState.CLOSED]
)
def test_github_source_leaves_an_unmerged_pull_request_out_of_the_merged(
    state: RestPullRequestState,
):
    """
    Neither an open pull request nor one closed without a merge was merged.
    """
    source = a_source_listing(
        api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.STATE: state.value})
    )

    assert (
        source.merged_since(
            repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
        )
        == {}
    )


def test_github_source_reads_only_the_merges_of_the_repository_asked_about():
    """
    A pull request of another repository the source has read is left out.
    """
    merged = merged_pull_request(MERGED_PULL_REQUEST, MergePeriod.START.value)
    source = a_source_listing(merged)
    source.pull_requests[ELSEWHERE_PULL_REQUEST] = PullRequestRecord.from_api(
        api_record=merged_pull_request(ELSEWHERE_PULL_REQUEST, MergePeriod.START.value)
    )

    read = source.merged_since(
        repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
    )

    assert list(read) == [MERGED_PULL_REQUEST]


def test_github_source_cannot_tell_the_merges_of_a_repository_it_cannot_read():
    """
    That is not the same as nothing merged.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(refusal=HTTPStatus.FORBIDDEN)
    )

    read = source.merged_since(
        repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
    )

    assert read is None


@pytest.mark.parametrize(
    "pages_before_the_refusal",
    [0, 1],
    ids=["the whole listing", "a later page"],
)
def test_github_source_raises_when_the_listing_of_merges_is_refused(
    pages_before_the_refusal: int,
):
    """
    A part of the listing would read as all that was merged.
    """
    path = listing_path(UPSTREAM_REPOSITORY)
    merged = merged_pull_request(MERGED_PULL_REQUEST, MergePeriod.START.value)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(UPSTREAM_REPOSITORY),
            pages={path: [[merged]] * pages_before_the_refusal},
            listings_cut_short=frozenset({path}),
            refusal=HTTPStatus.FORBIDDEN,
        )
    )

    with pytest.raises(GitHubRequestFailed):
        source.merged_since(
            repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
        )


def test_a_source_that_lists_nothing_cannot_tell_what_was_merged():
    """
    Neither which pull requests nor how many lines.
    """
    source = RecordedPullRequestSource()

    read = source.merged_since(
        repository=UPSTREAM_REPOSITORY, moment=MergePeriod.START.value
    )

    assert read is None
    assert source.changed_line_counts(reference=MERGED_PULL_REQUEST) is None


# %% reading the lines a pull request changes


def test_github_source_reads_the_lines_a_merged_pull_request_adds_and_deletes():
    """
    The lines added and deleted stay apart, as its read on its own gives them.
    """
    own_read = merged_pull_request(MERGED_PULL_REQUEST, MergePeriod.START.value) | {
        PullRequestField.ADDITIONS.key: 120,
        PullRequestField.DELETIONS.key: 30,
    }
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={pull_request_path(MERGED_PULL_REQUEST): own_read}
        )
    )

    read = source.changed_line_counts(reference=MERGED_PULL_REQUEST)

    assert read == ChangedLineCounts.from_json(data=own_read)


def test_github_source_leaves_the_changed_lines_of_an_odd_answer_unread(
    caplog: pytest.LogCaptureFixture,
):
    """
    An answer without the counts is reported rather than read as no lines.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={pull_request_path(MERGED_PULL_REQUEST): {}}
        )
    )

    assert source.changed_line_counts(reference=MERGED_PULL_REQUEST) is None
    assert str(MERGED_PULL_REQUEST) in caplog.text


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


@pytest.mark.parametrize(
    "answer",
    [
        None,
        [],
        {},
        {"data": {"repository": None}},
        {"data": {"repository": {"pullRequests": {"nodes": None}}}},
    ],
    ids=["null", "a list", "no data", "no repository", "no pull requests"],
)
def test_github_source_leaves_review_threads_of_an_odd_answer_unread(
    answer: Any, caplog: pytest.LogCaptureFixture
):
    """
    An answer of another shape is reported as a refused one is.
    """
    source = a_source_reading_review_threads(OPEN_PULL_REQUEST, [])
    source.client.write_answers = [answer]

    record = source.pull_request(reference=OPEN_PULL_REQUEST)

    assert (record.unresolved_review_thread_count, record.review_count) == (None, None)
    assert str(OPEN_PULL_REQUEST.repository) in caplog.text


def test_github_source_keeps_why_review_threads_could_not_be_listed(
    caplog: pytest.LogCaptureFixture,
):
    """
    In the words it reports the refusal in, once the repository was listed.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = a_source_reading_review_threads(
        OPEN_PULL_REQUEST, [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_REFUSED]
    )
    assert source.listing_failures_of(repository=repository) == {}

    source.pull_request(reference=OPEN_PULL_REQUEST)

    [reported] = caplog.messages
    [(listing, failure)] = source.listing_failures_of(repository=repository).items()
    assert listing is RepositoryListing.REVIEW_THREADS
    assert reported.endswith(f"stay unknown: {failure}")


def test_github_source_names_a_pull_request_whose_unresolved_threads_are_unknown():
    """
    #13 has more threads than the resolved one read; #14 has an unresolved one, so its
    owner hears of it anyway.

    Anybody can read the repository.
    """
    source = a_source_reading_review_threads(
        OPEN_PULL_REQUEST,
        [RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_BEYOND_ONE_PAGE],
    )
    repository = OPEN_PULL_REQUEST.repository
    source.client.responses = {
        **source.client.responses,
        repository.api_path: json.loads(
            DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding="utf-8")
        ),
    }

    source.pull_request(reference=OPEN_PULL_REQUEST)

    assert source.listing_failures_of(repository=OPEN_PULL_REQUEST.repository) == {
        RepositoryListing.REVIEW_THREADS: "only the first 1 of #13 were read"
    }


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


@pytest.mark.parametrize(
    "status",
    [
        HTTPStatus.GONE,
        HTTPStatus.INTERNAL_SERVER_ERROR,
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.UNAUTHORIZED,
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.UNAVAILABLE_FOR_LEGAL_REASONS,
    ],
)
def test_github_source_lists_no_issues_of_a_repository_that_refuses_the_listing(
    status: HTTPStatus, caplog: pytest.LogCaptureFixture
):
    """
    Whatever the refusal is, it is reported, and nothing else of the repository is read.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(client=RecordedGitHubClient(refusal=status))

    assert source.open_issues(repository=repository) == []
    assert str(repository) in caplog.text
    assert source.client.reads == [issue_listing_path(repository)]


@pytest.mark.parametrize(
    "page",
    [None, {}, [None], [{"number": 1}]],
    ids=["null", "an object", "a null issue", "an issue without its title"],
)
def test_github_source_lists_no_issues_of_an_odd_answer(
    page: Any, caplog: pytest.LogCaptureFixture
):
    """
    A part of the issues would read as all of them, so none are listed.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(pages={issue_listing_path(repository): [page]})
    )

    assert source.open_issues(repository=repository) == []
    assert str(repository) in caplog.text


def test_github_source_keeps_an_issue_whose_people_are_null():
    """
    The account that opened it is gone, and nobody is assigned to it.
    """
    repository = OPEN_PULL_REQUEST.repository
    entry, *_ = recorded_answer(RecordedRankedWorkAnswer.OPEN_ISSUES)
    entry |= {"user": None, "assignees": None}
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(pages={issue_listing_path(repository): [[entry]]})
    )

    (issue,) = source.open_issues(repository=repository)

    assert (issue.number, issue.author.login, issue.assignees) == (
        entry["number"],
        Author.unknown_login,
        (),
    )


def test_github_source_lists_no_issues_when_a_later_page_is_refused(
    caplog: pytest.LogCaptureFixture,
):
    """
    A part of the issues would read as all of them, so none are listed.
    """
    repository = OPEN_PULL_REQUEST.repository
    path = issue_listing_path(repository)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={path: [recorded_answer(RecordedRankedWorkAnswer.OPEN_ISSUES)]},
            listings_cut_short=frozenset({path}),
            refusal=HTTPStatus.FORBIDDEN,
        )
    )

    assert source.open_issues(repository=repository) == []
    assert str(repository) in caplog.text


def test_github_source_asks_for_the_issue_listing_once():
    """
    Finding out whether the listing is refused reads no page a second time.
    """
    repository = OPEN_PULL_REQUEST.repository
    path = issue_listing_path(repository)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository), pages={path: [[]]}
        )
    )

    source.open_issues(repository=repository)

    assert source.client.reads.count(path) == 1


def test_github_source_keeps_why_issues_could_not_be_listed(
    caplog: pytest.LogCaptureFixture,
):
    """
    In the words it reports the refusal in.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(refusal=HTTPStatus.FORBIDDEN)
    )
    assert source.listing_failures_of(repository=repository) == {}

    source.open_issues(repository=repository)

    [reported] = caplog.messages
    failure = source.listing_failures_of(repository=repository)[
        RepositoryListing.ISSUES
    ]
    assert reported.endswith(f"left out: {failure}")


def test_issues_that_are_turned_off_are_not_unread():
    """
    The repository has none, so a ranking without them lacks nothing.
    """
    repository = OPEN_PULL_REQUEST.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(refusal=HTTPStatus.GONE)
    )

    assert source.open_issues(repository=repository) == []
    assert source.listing_failures_of(repository=repository) == {}


@pytest.mark.parametrize(
    ("client", "visibility"),
    [
        (
            visibility_client(public=[OPEN_PULL_REQUEST.repository]),
            RepositoryVisibility.PUBLIC,
        ),
        (
            visibility_client(private=[OPEN_PULL_REQUEST.repository]),
            RepositoryVisibility.PRIVATE,
        ),
        (visibility_client(), RepositoryVisibility.UNREADABLE),
    ],
    ids=["public", "private", "refused"],
)
def test_github_source_says_who_can_read_a_repository(
    client: PathAnsweringClient, visibility: RepositoryVisibility
):
    """
    A refused read is no reason to fail.
    """
    source = GitHubPullRequestSource(client=client)

    assert source.visibility_of(repository=OPEN_PULL_REQUEST.repository) == visibility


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


@pytest.mark.parametrize("answer", [None, [], {"login": None}])
def test_github_source_reads_no_account_from_an_odd_answer(
    answer: Any, caplog: pytest.LogCaptureFixture
):
    """
    An answer naming no account is reported as a refused one is.
    """
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={str(GitHubPath.AUTHENTICATED_USER): answer}
        )
    )

    assert source.account() is None
    assert "which account" in caplog.text


def test_github_source_reads_no_account_when_github_names_none(
    caplog: pytest.LogCaptureFixture,
):
    """
    An Actions token is refused the account, which is reported.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient())

    assert source.account() is None
    assert "which account" in caplog.text


@pytest.mark.parametrize(
    ("kind", "is_a_person"), [("User", True), ("Organization", False)]
)
def test_github_source_reads_the_account_of_a_person_only(kind: str, is_a_person: bool):
    """
    An organization is no person.
    """
    account = GitHubAccount(login="the-owner")
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={account.api_path: {"login": account.login, "type": kind}}
        )
    )

    assert source.personal_account(login=account.login) == (
        account if is_a_person else None
    )


def test_github_source_reads_a_persons_login_as_github_spells_it():
    """
    The login asked for differs in letter case from GitHub's.
    """
    asked, spelled = GitHubAccount(login="THE-OWNER"), "The-Owner"
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={asked.api_path: {"login": spelled, "type": "User"}}
        )
    )

    assert source.personal_account(login=asked.login) == GitHubAccount(login=spelled)


def test_github_source_reads_a_persons_number():
    """
    The number stays when the login changes, so it is no part of telling two accounts
    apart by login.
    """
    account = GitHubAccount(login="the-owner", account_id=4711)
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={
                account.api_path: {
                    "login": account.login,
                    "id": account.account_id,
                    "type": "User",
                }
            }
        )
    )

    person = source.personal_account(login=account.login)

    assert person.account_id == account.account_id
    assert person == GitHubAccount(login=account.login)


def test_github_source_reads_no_person_from_a_refused_read(
    caplog: pytest.LogCaptureFixture,
):
    """
    The refusal is reported.
    """
    source = GitHubPullRequestSource(client=RecordedGitHubClient())

    assert source.personal_account(login="the-owner") is None
    assert "the-owner" in caplog.text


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
