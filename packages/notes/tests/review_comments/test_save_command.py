"""
Tests for the commands of review_comments: what a session resolving a pull request reads
of what its reviewers said, and what a session start says it collected.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import PurePosixPath

import pytest

from basstler.environment import EnvironmentFlag, GitHubCredentialVariable
from basstler.github.client import GitHubRestClient
from basstler.github.issue import IssueListing, IssueState, PostedIssueComment
from basstler.github.repository import HasRepository
from basstler.github.rest_models import RestReview
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.__main__ import collect, save
from basstler.review_comments.locations import ReviewCommentLocation
from basstler.review_comments.records import CollectionMark, PullRequestReviewRecord
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    UPSTREAM,
    make_reader,
    pull_request_responses,
)
from basstler_testing.upstream_reviews.replay import (
    RecordedRestResponse,
    ReplayingRestClient,
)

REVIEW = RestReview.from_json(data=RecordedRestResponse.REVIEWS.load()[0][0])
"""
The recorded review that requests changes in its own text, not in a thread.
"""

COMMENT = PostedIssueComment(
    body="Must fix: the report is lost.\n```\n@everyone \x1b[2J\n```",
    author_login=REVIEW.author.login,
    created_at=REVIEW.submitted_at,
)
"""
A reviewer's comment on the pull request itself, whose code block, mention and terminal
escape must reach the reader as text.
"""

LAST_COLLECTION = CollectionMark(datetime(2026, 8, 6, 10, tzinfo=UTC))
"""
When the recorded upstream's comments were last collected.
"""

# %% the session running the command


@pytest.fixture
def cloud_session(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A cloud session in a clone of the recorded upstream, whose GitHub answers with the
    recorded pull request and :data:`COMMENT` on it.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            PurePosixPath(".claude/personal/notes.md"): "- a rule\n",
            PurePosixPath(ReviewCommentLocation.COLLECTION.as_posix()): json.dumps(
                LAST_COLLECTION.to_json()
            ),
        }
    )
    scratch_repository.add_remote(name="origin", url=UPSTREAM.clone_url)
    scratch_repository.serve_notes_remote_as(clone_url=UPSTREAM.clone_url)
    updated = json.loads(TextFile(path=DatasetLocation.ISSUES_UPDATED_SINCE).read())
    listing = IssueListing(state=IssueState.ALL, since=LAST_COLLECTION.collected_at)
    github = ReplayingRestClient(
        responses={
            **pull_request_responses(),
            UPSTREAM.issue_comments_path(number=NUMBER): [[COMMENT.to_json()]],
            UPSTREAM.issue_listing_path(query=listing.query): [
                [entry for entry in page if entry["number"] == NUMBER]
                for page in updated
            ],
        }
    )
    monkeypatch.setattr(
        GitHubRestClient, "get", lambda _, *, path: github.get(path=path)
    )
    monkeypatch.setattr(
        GitHubRestClient, "get_pages", lambda _, *, path: github.get_pages(path=path)
    )
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY,
        scratch_repository.project_root.as_posix(),
    )
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)
    monkeypatch.setenv(GitHubCredentialVariable.GH_TOKEN, "a-token")


# %% what the command prints


def test_saving_prints_what_a_reviewer_said_in_a_thread(
    cloud_session: None, capsys: pytest.CaptureFixture[str]
):
    """
    Every comment of the pull request's review threads is printed.
    """
    threads = make_reader(pull_request_responses()).read_review_threads(
        pull_request_number=NUMBER
    )

    save(pull_request=NUMBER)

    printed = capsys.readouterr().out
    assert [
        comment.page_url
        for thread in threads
        for comment in thread.comments
        if comment.page_url not in printed
    ] == []


def test_saving_prints_what_a_reviewer_said_in_the_review_itself(
    cloud_session: None, capsys: pytest.CaptureFixture[str]
):
    """
    The text a review was submitted with belongs to no thread, and is printed too.
    """
    save(pull_request=NUMBER)

    assert REVIEW.body in capsys.readouterr().out


def test_saving_prints_what_a_reviewer_commented_on_the_pull_request(
    cloud_session: None, capsys: pytest.CaptureFixture[str]
):
    """
    A comment on the pull request itself belongs to no thread, and is printed too.
    """
    save(pull_request=NUMBER)

    printed = PullRequestReviewRecord.from_json(
        data=json.loads(capsys.readouterr().out),
        read=HasRepository(repository=UPSTREAM),
    )
    assert printed.comments == [COMMENT]


def test_text_from_a_stranger_stays_inside_one_printed_line(
    cloud_session: None, capsys: pytest.CaptureFixture[str]
):
    """
    A comment holding line breaks, a code fence and a terminal escape is printed as one
    JSON string.
    """
    save(pull_request=NUMBER)

    lines = capsys.readouterr().out.splitlines()
    assert [line.strip() for line in lines if "Must fix" in line] == [
        f'"body": {json.dumps(COMMENT.body)},'
    ]


def test_collecting_prints_the_pull_requests_and_all_that_was_collected(
    cloud_session: None, capsys: pytest.CaptureFixture[str]
):
    """
    A session start collects more than the comments on lines of code, and says so.
    """
    collect()

    printed = capsys.readouterr().out
    assert [
        collected
        for collected in (f"#{NUMBER}", "review threads", "reviews", "comments")
        if collected not in printed
    ] == []
