"""
Tests for review_comments/collection.py: saving at session start the review comments of
the pull requests updated since the last collection that no resolve read.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.issue import IssueListing, IssueState
from basstler.github.repository import PullRequestReference
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.__main__ import collect
from basstler.review_comments.collection import ReviewCommentCollection
from basstler.review_comments.notes import ReviewCommentNotes, ReviewCommentWrite
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.text_file import TextFile

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    PULL_REQUEST,
    UPSTREAM,
    make_reader,
    pull_request_responses,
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


def notes_commit_count(repository: ScratchRepository) -> int:
    """
    :param repository: The scratch clone whose notes remote to count.
    :return: How many commits the notes remote's branch holds.
    """
    return int(
        GitCommandRunner(working_directory=repository.notes_remote_path).run(
            "rev-list", "--count", ScratchBranch.PERSONAL_NOTES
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
            ): json.loads(TextFile(path=DatasetLocation.ISSUES_UPDATED_SINCE).read())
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


def test_a_collected_pull_request_s_comments_are_saved(collected_before):
    """
    The pull request read is saved as read at the collection's time.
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
    )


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
        "config",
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
