"""
Tests for reading an upstream pull request over REST, as a Claude Code session does,
held to the same report as the GraphQL reader for the same recorded pull request.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_models import (
    ReviewDiscussion,
    UpstreamPullRequestSnapshot,
)
from basstler.github.rest_models import (
    RestPullRequestSummary,
    RestReviewComment,
)
from basstler.github.states import CheckOutcome, CombinedCheckState, PullRequestState
from basstler.locations import ClaudeCodeVariable
from basstler.upstream_reviews.exceptions import (
    UpstreamPullRequestNotFound,
)
from basstler.upstream_reviews.readers import (
    ReadSource,
    RestPullRequestReader,
    UpstreamPullRequestReader,
)
from basstler.upstream_reviews.report import (
    ReportText,
    UpstreamPullRequestReport,
)
from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    ROUTE,
    UPSTREAM,
    Example,
    make_reader,
    graphql_reader,
    pull_request_responses,
    read_over_graphql,
)
from basstler_testing.upstream_reviews.replay import (
    RecordedRestResponse,
    ReplayingRestClient,
)


def graphql_report(include_resolved: bool) -> str:
    """
    :param include_resolved: Whether to list resolved threads too.
    :return: The report the GraphQL reader renders for the recorded pull request.
    """
    return UpstreamPullRequestReport(
        snapshot=read_over_graphql(), include_resolved=include_resolved
    ).render()


# %% the same answer as GraphQL


@pytest.mark.parametrize("include_resolved", [False, True])
def test_the_rest_read_reports_what_the_graphql_read_does(include_resolved: bool):
    """
    Both readers describe one pull request, so a session and a runner tell the user the
    same thing.
    """
    snapshot = make_reader(pull_request_responses()).read_current_state(
        pull_request_number=NUMBER
    )

    assert UpstreamPullRequestReport(
        snapshot=snapshot, include_resolved=include_resolved
    ).render() == graphql_report(include_resolved)


# %% what a reviewer has not submitted yet


def test_a_review_not_submitted_is_left_out_of_the_rest_read():
    """
    REST lists a pending review to its author, without the time it was submitted at.
    """
    responses = pull_request_responses()
    responses[ROUTE.reviews(number=NUMBER)] = (
        RecordedRestResponse.REVIEWS_WITH_A_DRAFT.load()
    )

    snapshot = make_reader(responses).read_current_state(pull_request_number=NUMBER)

    assert snapshot.reviews == read_over_graphql().reviews


@pytest.mark.parametrize(
    "comments",
    [
        pytest.param(RecordedRestResponse.REVIEW_COMMENTS, id="drafts not listed"),
        pytest.param(
            RecordedRestResponse.REVIEW_COMMENTS_WITH_DRAFTS, id="drafts listed"
        ),
    ],
)
def test_a_pending_review_s_comments_are_left_out_of_the_rest_read(
    comments: RecordedRestResponse,
):
    """
    The pending review replies in one thread and starts another, which reads as if it
    did neither.
    """
    responses = pull_request_responses()
    responses[ROUTE.reviews(number=NUMBER)] = (
        RecordedRestResponse.REVIEWS_WITH_A_DRAFT.load()
    )
    responses[ROUTE.review_threads(number=NUMBER)] = (
        RecordedRestResponse.REVIEW_THREADS_WITH_DRAFTS.load()
    )
    responses[ROUTE.review_comments(number=NUMBER)] = comments.load()

    without_drafts = make_reader(pull_request_responses())

    assert (
        make_reader(responses).read_current_state(pull_request_number=NUMBER).threads
        == without_drafts.read_current_state(pull_request_number=NUMBER).threads
    )


def test_a_comment_of_a_review_that_is_not_listed_is_left_out():
    """
    A review not sent yet can be begun or thrown away between the two requests, so that
    only its comments are listed.
    """
    responses = pull_request_responses()
    responses[ROUTE.review_comments(number=NUMBER)] = (
        RecordedRestResponse.REVIEW_COMMENTS_WITH_DRAFTS.load()
    )
    responses[ROUTE.review_threads(number=NUMBER)] = (
        RecordedRestResponse.REVIEW_THREADS_WITH_DRAFTS.load()
    )

    without_drafts = make_reader(pull_request_responses())

    assert make_reader(responses).read_review_discussion(
        pull_request_number=NUMBER
    ) == without_drafts.read_review_discussion(pull_request_number=NUMBER)


def test_a_comment_that_names_no_review_is_kept():
    """
    GitHub may name no review for a comment, which no list of reviews can then hold.
    """
    responses = pull_request_responses()
    responses[ROUTE.reviews(number=NUMBER)] = [
        [
            {**review, "id": identifier}
            for page in RecordedRestResponse.REVIEWS.load()
            for identifier, review in enumerate(page, start=1)
        ]
    ]
    responses[ROUTE.review_comments(number=NUMBER)] = [
        [{**comment, "pull_request_review_id": None} for comment in page]
        for page in RecordedRestResponse.REVIEW_COMMENTS.load()
    ]

    discussion = make_reader(responses).read_review_discussion(
        pull_request_number=NUMBER
    )

    assert discussion.threads == make_reader(
        pull_request_responses()
    ).read_review_threads(pull_request_number=NUMBER)


# %% threads


def test_a_thread_gathers_its_comments_from_every_page():
    """
    A thread gathers its comments from every page.
    """
    snapshot = make_reader(pull_request_responses()).read_current_state(
        pull_request_number=NUMBER
    )

    [middle] = [thread for thread in snapshot.threads if thread.line == 506]
    assert [comment.author.login for comment in middle.comments] == [
        "first-reviewer",
        "pull-request-author",
    ]


def test_a_thread_carries_its_resolved_and_outdated_state():
    """
    A thread carries its resolved and outdated state.
    """
    snapshot = make_reader(pull_request_responses()).read_current_state(
        pull_request_number=NUMBER
    )

    assert [
        (thread.is_resolved, thread.is_outdated) for thread in snapshot.threads
    ] == [
        (True, False),
        (False, False),
        (False, True),
    ]


def quoted_code(snapshot: UpstreamPullRequestSnapshot) -> list[str]:
    """
    :param snapshot: A read of the recorded pull request.
    :return: The diff hunk each comment quotes, thread by thread.
    """
    return [
        comment.quoted_code
        for thread in snapshot.threads
        for comment in thread.comments
    ]


@pytest.mark.parametrize(
    "snapshot",
    [
        pytest.param(
            lambda: make_reader(pull_request_responses()).read_current_state(
                pull_request_number=NUMBER
            ),
            id="rest",
        ),
        pytest.param(read_over_graphql, id="graphql"),
    ],
)
def test_a_comment_quotes_the_code_it_was_written_on(snapshot):
    """
    The recorded comments are listed in the order their threads hold them.
    """
    assert quoted_code(snapshot()) == [
        RestReviewComment.from_json(data=entry).quoted_code
        for page in RecordedRestResponse.REVIEW_COMMENTS.load()
        for entry in page
    ]


def test_the_threads_alone_are_read_from_their_two_routes():
    """
    Reading the threads alone skips the pull request, its reviews and its checks.
    """
    client = ReplayingRestClient(responses=pull_request_responses())
    reader = RestPullRequestReader(
        client=client, upstream_repository=UPSTREAM, fork_owner=Example.FORK_OWNER
    )

    threads = reader.read_review_threads(pull_request_number=NUMBER)

    assert (threads, client.calls) == (
        make_reader(pull_request_responses())
        .read_current_state(pull_request_number=NUMBER)
        .threads,
        [ROUTE.review_comments(number=NUMBER), ROUTE.review_threads(number=NUMBER)],
    )


def test_the_reviews_and_threads_are_read_from_their_three_routes():
    """
    Reading what the reviewers said skips the pull request and its checks.
    """
    client = ReplayingRestClient(responses=pull_request_responses())
    reader = RestPullRequestReader(
        client=client, upstream_repository=UPSTREAM, fork_owner=Example.FORK_OWNER
    )

    discussion = reader.read_review_discussion(pull_request_number=NUMBER)

    full_read = make_reader(pull_request_responses()).read_current_state(
        pull_request_number=NUMBER
    )
    assert (discussion, client.calls) == (
        ReviewDiscussion(reviews=full_read.reviews, threads=full_read.threads),
        [
            ROUTE.review_comments(number=NUMBER),
            ROUTE.reviews(number=NUMBER),
            ROUTE.review_threads(number=NUMBER),
        ],
    )


def test_the_graphql_read_of_the_threads_alone_is_its_full_read_s():
    """
    GraphQL reads the threads in the same query as the rest.
    """
    assert (
        graphql_reader().read_review_threads(pull_request_number=NUMBER)
        == read_over_graphql().threads
    )


def test_a_comment_no_longer_listed_is_left_out_of_its_thread():
    """
    A comment deleted between the two reads leaves the rest of its thread readable.
    """
    responses = pull_request_responses()
    threads = RecordedRestResponse.REVIEW_THREADS.load()
    threads[1]["comment_ids"].append(1)
    responses[ROUTE.review_threads(number=NUMBER)] = threads

    snapshot = make_reader(responses).read_current_state(pull_request_number=NUMBER)

    assert len(snapshot.threads[1].comments) == 2


# %% checks


def test_check_runs_and_commit_statuses_are_read_together_in_order():
    """
    Check runs and commit statuses are read together in order.
    """
    checks = (
        make_reader(pull_request_responses())
        .read_current_state(pull_request_number=NUMBER)
        .checks
    )

    assert [(result.name, result.outcome) for result in checks.results] == [
        ("test (krrood)", CheckOutcome.SUCCESS),
        ("test (robokudo)", CheckOutcome.FAILURE),
        ("test (coraplex)", CheckOutcome.PENDING),
        ("continuous-integration/legacy", CheckOutcome.ERROR),
    ]


def test_a_head_commit_nothing_reported_against_has_no_checks():
    """
    A head commit nothing reported against has no checks.
    """
    responses = pull_request_responses(
        RecordedRestResponse.CHECK_RUNS_NONE, RecordedRestResponse.STATUS_NONE
    )

    assert (
        make_reader(responses).read_current_state(pull_request_number=NUMBER).checks
        is None
    )


def test_the_report_of_a_head_no_check_tested_names_no_success():
    """
    The checks were all skipped or neutral, so the report says none reported how the
    commit does.
    """
    snapshot = make_reader(
        pull_request_responses(
            check_runs=RecordedRestResponse.CHECK_RUNS_NONE_TESTED,
            status=RecordedRestResponse.STATUS_NONE,
        )
    ).read_current_state(pull_request_number=NUMBER)

    rendered = UpstreamPullRequestReport(snapshot=snapshot).render()

    assert f"{ReportText.CHECKS_HEADING}: {CombinedCheckState.NOT_REPORTED}" in rendered


def test_a_report_listing_untested_checks_does_not_call_them_unreported():
    """
    Both checks are listed by name below the verdict, so they did report.
    """
    snapshot = make_reader(
        pull_request_responses(
            check_runs=RecordedRestResponse.CHECK_RUNS_NONE_TESTED,
            status=RecordedRestResponse.STATUS_NONE,
        )
    ).read_current_state(pull_request_number=NUMBER)

    rendered = UpstreamPullRequestReport(snapshot=snapshot).render()

    assert all(f"**{result.name}**" in rendered for result in snapshot.checks.results)
    assert "report" not in CombinedCheckState.NOT_REPORTED


@pytest.mark.parametrize(
    ("outcomes", "verdict"),
    [
        ([CheckOutcome.SUCCESS, CheckOutcome.FAILURE], CombinedCheckState.FAILURE),
        ([CheckOutcome.SUCCESS, CheckOutcome.TIMED_OUT], CombinedCheckState.FAILURE),
        ([CheckOutcome.ERROR, CheckOutcome.PENDING], CombinedCheckState.ERROR),
        ([CheckOutcome.SUCCESS, CheckOutcome.PENDING], CombinedCheckState.PENDING),
        ([CheckOutcome.SUCCESS, CheckOutcome.EXPECTED], CombinedCheckState.EXPECTED),
        (
            [CheckOutcome.SUCCESS, CheckOutcome.NEUTRAL, CheckOutcome.SKIPPED],
            CombinedCheckState.SUCCESS,
        ),
    ],
)
def test_the_verdict_is_the_worst_outcome_reported(
    outcomes: list[CheckOutcome], verdict: CombinedCheckState
):
    """
    REST carries no combined state of its own, so the verdict GitHub computes is
    computed here, the way GitHub does.
    """
    assert CombinedCheckState.over(outcomes=outcomes) is verdict


# %% finding the pull request a branch opened


def test_a_branch_resolves_to_its_open_pull_request_over_a_merged_one():
    """
    A branch resolves to its open pull request over a merged one.
    """
    reader = make_reader(
        {
            ROUTE.pull_requests_for_head(
                owner=Example.FORK_OWNER, branch=Example.BRANCH
            ): RecordedRestResponse.PULL_REQUESTS_FOR_BRANCH.load()
        }
    )

    assert reader.resolve_pull_request_number(branch=Example.BRANCH) == NUMBER


def test_the_search_names_the_fork_owner_and_the_branch():
    """
    The search names the fork owner and the branch.
    """
    path = ROUTE.pull_requests_for_head(owner=Example.FORK_OWNER, branch=Example.BRANCH)

    assert f"head={Example.FORK_OWNER}:{Example.BRANCH}" in path
    assert "state=all" in path


def test_a_branch_path_is_escaped_in_the_search():
    """
    A branch path is escaped in the search.
    """
    path = ROUTE.pull_requests_for_head(
        owner=Example.FORK_OWNER, branch="feature/part&more"
    )

    assert "feature%2Fpart%26more" in path


@pytest.mark.parametrize(
    "recorded",
    [
        RecordedRestResponse.PULL_REQUESTS_FOR_BRANCH_FOREIGN_OWNER,
        RecordedRestResponse.PULL_REQUESTS_FOR_BRANCH_NONE,
    ],
)
def test_a_branch_with_no_pull_request_of_the_forks_own_is_not_found(
    recorded: RecordedRestResponse,
):
    """
    A branch with no pull request of the forks own is not found.
    """
    reader = make_reader(
        {
            ROUTE.pull_requests_for_head(
                owner=Example.FORK_OWNER, branch=Example.BRANCH
            ): recorded.load()
        }
    )

    with pytest.raises(UpstreamPullRequestNotFound):
        reader.resolve_pull_request_number(branch=Example.BRANCH)


def test_a_closed_pull_request_that_merged_reads_as_merged():
    """
    A closed pull request that merged reads as merged.
    """
    [merged, _] = RecordedRestResponse.PULL_REQUESTS_FOR_BRANCH.load()[0]

    summary = RestPullRequestSummary.from_json(data=merged)

    assert summary.branch_pull_request.state is PullRequestState.MERGED


# %% which reader runs


def test_a_claude_code_cloud_session_reads_over_rest(monkeypatch):
    """
    A claude code cloud session reads over rest.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")

    assert ReadSource.detect() is ReadSource.REST


def test_anywhere_else_reads_over_graphql(monkeypatch):
    """
    Anywhere else reads over graphql.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)

    assert ReadSource.detect() is ReadSource.GRAPHQL


@pytest.mark.parametrize(
    ("source", "reader_type"),
    [
        (ReadSource.REST, RestPullRequestReader),
        (ReadSource.GRAPHQL, UpstreamPullRequestReader),
    ],
)
def test_each_source_builds_its_own_reader(source: ReadSource, reader_type: type):
    """
    Each source builds its own reader.
    """
    reader = source.reader(upstream_repository=UPSTREAM, fork_owner=Example.FORK_OWNER)

    assert isinstance(reader, reader_type)
