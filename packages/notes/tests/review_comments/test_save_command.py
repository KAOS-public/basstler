"""
Tests for the ``save`` command of review_comments: what a session resolving a pull
request reads of what its reviewers said.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.environment import EnvironmentFlag
from basstler.github.client import GitHubRestClient
from basstler.github.issue import PostedIssueComment
from basstler.github.rest_models import RestReview
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.__main__ import save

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
    body="Must fix: the report is lost when two sessions save at once.",
    author_login=REVIEW.author.login,
    created_at=REVIEW.submitted_at,
)
"""
A reviewer's comment on the pull request itself, not on a line of its diff.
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
        files={PurePosixPath(".claude/personal/notes.md"): "- a rule\n"}
    )
    scratch_repository.add_remote(name="origin", url=UPSTREAM.clone_url)
    scratch_repository.serve_notes_remote_as(clone_url=UPSTREAM.clone_url)
    github = ReplayingRestClient(
        responses={
            **pull_request_responses(),
            UPSTREAM.issue_comments_path(number=NUMBER): [[COMMENT.to_json()]],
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

    assert COMMENT.body in capsys.readouterr().out
