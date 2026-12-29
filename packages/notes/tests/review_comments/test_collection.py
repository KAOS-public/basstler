"""
Tests for review_comments/collection.py: saving at session start the review comments of
the pull requests updated since the last collection that no resolve read.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.issue import IssueListing, IssueState, PostedIssueComment
from basstler.github.repository import PullRequestReference
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.__main__ import collect
from basstler.github.review_models import Author
from basstler.github.rest_models import RestReview
from basstler.review_comments.collection import ReviewCommentCollection
from basstler.review_comments.notes import ReviewCommentNotes, ReviewCommentWrite
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.text_file import TextFile
from basstler.upstream_reviews.readers import (
    PullRequestSource,
    UpstreamPullRequestReader,
)

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    PULL_REQUEST,
    ROUTE,
    UPSTREAM,
    make_reader,
    pull_request_responses,
)
from basstler_testing.upstream_reviews.replay import (
    RecordedResponse,
    RecordedRestResponse,
    ReplayingClient,
)

LAST_COLLECTION = datetime(2026, 8, 6, 10, tzinfo=UTC)
"""
When the recorded upstream's comments were last collected.
"""

NOW = datetime(2026, 8, 6, 12, tzinfo=UTC)
"""
When the collection under test runs.
"""

RESOLVED_NUMBER = 512
"""
The recorded pull request a resolve read after its last update.
"""

RESOLVED_AT = datetime(2026, 8, 6, 10, 45, tzinfo=UTC)
"""
When that resolve read it, after its update at half past ten.
"""

COMMENT = PostedIssueComment(
    body="Fit to merge.",
    author_login="second-reviewer",
    created_at="2026-08-06T11:30:00Z",
)
"""
The one comment on the recorded pull request itself.
"""


def notes_commit_count(repository: ScratchRepository) -> int:
    """
    :param repository: The scratch clone whose notes remote to count.
    :return: How many commits the notes remote's branch holds.
    """
    return int(
        GitCommandRunner(working_directory=repository.notes_remote_path).run(
            GitSubcommand.REVISION_LIST, GitOption.COUNT, ScratchBranch.PERSONAL_NOTES
        )
    )


def collection(notes: ReviewCommentNotes) -> ReviewCommentCollection:
    """
    :param notes: The notes collected into.
    :return: A collection reading the recorded pull request and the recorded listing of
        what was updated since :data:`LAST_COLLECTION`.
    """
    github = RecordedGitHubClient(
        pages={
            UPSTREAM.issue_listing_path(
                query=IssueListing(state=IssueState.ALL, since=LAST_COLLECTION).query
            ): json.loads(TextFile(path=DatasetLocation.ISSUES_UPDATED_SINCE).read()),
            UPSTREAM.issue_comments_path(number=NUMBER): [[COMMENT.to_json()]],
        }
    )
    return ReviewCommentCollection(
        notes=notes,
        pull_request_source=make_reader(pull_request_responses()),
        github=github,
    )


# %% the first collection


def test_the_first_collection_reads_no_pull_request(notes):
    """
    With no last collection, nothing counts as updated since.
    """
    assert collection(notes).collect(now=NOW) == []


def test_the_first_collection_starts_the_record_from_now(notes):
    """
    The next collection reads what is updated from the first one on.
    """
    collection(notes).collect(now=NOW)
    notes.branch.fetch()

    assert notes.last_collection() == NOW


# %% a later collection


@pytest.fixture
def collected_before(notes: ReviewCommentNotes) -> ReviewCommentNotes:
    """
    The notes, last collected at :data:`LAST_COLLECTION`, holding the record of the pull
    request a resolve read since.
    """
    resolved = PullRequestReviewRecord(
        pull_request=PullRequestReference(repository=UPSTREAM, number=RESOLVED_NUMBER),
        read_at=RESOLVED_AT,
        threads={},
    )
    notes.save(
        write=ReviewCommentWrite(records=(resolved,), collected_at=LAST_COLLECTION)
    )
    return notes


def test_only_pull_requests_updated_since_and_read_by_no_resolve_are_read(
    collected_before,
):
    """
    The plain issue and the pull request a resolve read since its update are skipped.
    """
    assert collection(collected_before).collect(now=NOW) == [
        PullRequestReference(repository=UPSTREAM, number=NUMBER)
    ]


def test_everything_said_on_a_collected_pull_request_is_saved(collected_before):
    """
    The pull request read is saved with its threads, reviews and comments, as read at
    the collection's time.
    """
    collection(collected_before).collect(now=NOW)
    collected_before.branch.fetch()

    assert collected_before.saved(
        number=NUMBER
    ) == PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=make_reader(pull_request_responses()).read_review_threads(
            pull_request_number=NUMBER
        ),
        read_at=NOW,
        reviews=[
            RestReview.from_json(data=entry).review
            for page in RecordedRestResponse.REVIEWS.load()
            for entry in page
        ],
        comments=[COMMENT],
    )


# %% what one record holds


def source_listing_drafts_over_rest() -> PullRequestSource:
    """
    :return: A REST reader of the recorded pull request, as listed to somebody who began
        a review on it and has not sent it.
    """
    return make_reader(
        {
            **pull_request_responses(),
            ROUTE.reviews(
                number=NUMBER
            ): RecordedRestResponse.REVIEWS_WITH_A_DRAFT.load(),
            ROUTE.review_comments(
                number=NUMBER
            ): RecordedRestResponse.REVIEW_COMMENTS_WITH_DRAFTS.load(),
            ROUTE.review_threads(
                number=NUMBER
            ): RecordedRestResponse.REVIEW_THREADS_WITH_DRAFTS.load(),
        }
    )


def source_listing_drafts_over_graphql() -> PullRequestSource:
    """
    :return: A GraphQL reader of the same.
    """
    return UpstreamPullRequestReader(
        client=ReplayingClient(
            responses=[RecordedResponse.PULL_REQUEST_WITH_DRAFTS.load()]
        ),
        upstream_repository=UPSTREAM,
        fork_owner=UPSTREAM.owner,
    )


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(source_listing_drafts_over_rest, id="rest"),
        pytest.param(source_listing_drafts_over_graphql, id="graphql"),
    ],
)
def test_a_review_begun_but_not_sent_is_in_no_record(notes, source):
    """
    The recorded draft has a text of its own, a reply in a thread and a thread it
    starts, each opening with the same word.
    """
    record = replace(collection(notes), pull_request_source=source()).read_record(
        pull_request=PULL_REQUEST, read_at=NOW
    )

    texts = [review.body for review in record.reviews] + [
        comment.body
        for thread in record.threads.values()
        for comment in thread.comments
    ]
    assert [text for text in texts if text.startswith("Draft:")] == []
    assert "does quit mean here it is not printing it?" in texts


def test_words_of_a_deleted_account_are_saved_under_the_unknown_author(notes):
    """
    GitHub names no user for a review or a comment whose account is gone.
    """
    reviews = RecordedRestResponse.REVIEWS.load()
    reviews[0][0]["user"] = None
    reading = replace(
        collection(notes),
        pull_request_source=make_reader(
            {**pull_request_responses(), ROUTE.reviews(number=NUMBER): reviews}
        ),
        github=RecordedGitHubClient(
            pages={
                UPSTREAM.issue_comments_path(number=NUMBER): [
                    [{**COMMENT.to_json(), "user": None}]
                ]
            }
        ),
    )

    record = reading.read_record(pull_request=PULL_REQUEST, read_at=NOW)

    assert (record.reviews[0].author, record.comments) == (
        Author(login=Author.unknown_login),
        [replace(COMMENT, author_login=Author.unknown_login)],
    )


# %% the time of the last collection


def test_a_collection_moves_the_last_collection_to_now(collected_before):
    """
    The next collection reads what is updated from this one on.
    """
    collection(collected_before).collect(now=NOW)
    collected_before.branch.fetch()

    assert collected_before.last_collection() == NOW


def test_a_collection_finding_nothing_unread_pushes_nothing(
    collected_before, scratch_repository
):
    """
    With every updated pull request read since, the notes branch is left as it is.
    """
    read_since = PullRequestReviewRecord(
        pull_request=PULL_REQUEST, read_at=NOW, threads={}
    )
    collected_before.save(write=ReviewCommentWrite(records=(read_since,)))
    commits = notes_commit_count(scratch_repository)

    collected = collection(collected_before).collect(now=NOW)

    assert (collected, notes_commit_count(scratch_repository)) == ([], commits)


def test_without_a_notes_branch_nothing_is_collected(scratch_repository):
    """
    A clone with no personal notes has nowhere to keep comments.
    """
    scratch_repository.resolve_notes_remote_to()
    notes = ReviewCommentNotes(
        repository=UPSTREAM,
        branch=PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=scratch_repository.project_root, environment={}
            ),
            git=GitCommandRunner(working_directory=scratch_repository.project_root),
        ),
    )

    assert collection(notes).collect(now=NOW) is None


def test_nothing_is_collected_from_a_stand_in_for_notes_that_cannot_be_read(
    collected_before: ReviewCommentNotes, scratch_repository: ScratchRepository
):
    """
    What another remote holds of the notes is read, but nothing could be saved to it.
    """
    scratch_repository.track_notes_on_fork()
    notes_remote = scratch_repository.notes_remote_path
    fork = notes_remote.rename(notes_remote.with_name("fork.git"))
    scratch_repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.SET_URL, "fork", fork.as_posix()
    )

    assert collection(collected_before).collect(now=NOW) == []


# %% the command a session start runs


def test_notes_that_cannot_be_read_end_the_command_well_and_are_said_to_be_unread(
    scratch_repository: ScratchRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    A session start goes on without a connection, and is not told there are no notes.
    """
    unreachable = tmp_path / "unreachable"
    scratch_repository.add_remote(name=RemoteName.ORIGIN, url=UPSTREAM.clone_url)
    scratch_repository.run_git(
        GitSubcommand.CONFIGURATION,
        scratch_repository.url_rewriting_key(replacement=unreachable.as_posix()),
        UPSTREAM.clone_url,
    )
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY,
        scratch_repository.project_root.as_posix(),
    )
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, "a-token")

    exit_code = collect()

    line, *_ = capsys.readouterr().out.splitlines()
    assert exit_code == StackExitCode.SUCCESS
    assert unreachable.as_posix() in line
