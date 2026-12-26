"""
Reading a pull request's changes from the commit a reader chooses: its merge base, a
commit given, the commit before its last commits or the head of the viewer's last review.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.git.commit import GitCommit
from basstler.github.pull_request_changes import (
    CommitStart,
    LastCommitsStart,
    LastReviewStart,
    StartCommit,
    StartReason,
)

from basstler_testing.github.reviewed_pull_request import ReviewedHistory

# %% the commit the changes start at


def test_the_changes_start_at_the_commit_given(reviewed_history: ReviewedHistory):
    """
    The changes start at the commit given.
    """
    changes = reviewed_history.read(
        start=CommitStart(reference=reviewed_history.reviewed_commit.object_hash)
    )
    assert changes.commits.base_commit == reviewed_history.reviewed_commit


def test_the_changes_start_at_the_viewers_last_submitted_review(
    reviewed_history: ReviewedHistory,
):
    """
    Another account's later review and the viewer's pending review are passed over.
    """
    changes = reviewed_history.read(
        start=LastReviewStart(), reviews=reviewed_history.reviews
    )
    assert changes.start == StartCommit(
        commit=reviewed_history.reviewed_commit, reason=StartReason.LAST_REVIEW
    )


def test_without_a_review_of_the_viewer_the_changes_start_at_the_merge_base(
    reviewed_history: ReviewedHistory,
):
    """
    Without a review of the viewer the changes start at the merge base.
    """
    changes = reviewed_history.read(start=LastReviewStart())
    assert changes.start == StartCommit(
        commit=GitCommit(
            object_hash=reviewed_history.repository.git.merge_base(
                first=reviewed_history.base_branch_commit.object_hash,
                second=reviewed_history.head_commit.object_hash,
            )
        ),
        reason=StartReason.MERGE_BASE,
    )


def test_a_credential_github_names_no_account_for_starts_at_the_merge_base(
    reviewed_history: ReviewedHistory,
):
    """
    An Actions token has submitted no review, so the whole change is read.
    """
    changes = reviewed_history.read(
        start=LastReviewStart(), reviews=reviewed_history.reviews, account_refused=True
    )
    assert changes.start.reason == StartReason.MERGE_BASE


def test_the_last_commits_count_a_merge_as_one(reviewed_history: ReviewedHistory):
    """
    The head commit and the merge before it are the last two commits, so the changes
    start at the reviewed commit, not at a commit of the base branch.
    """
    changes = reviewed_history.read(start=LastCommitsStart(count=2))
    assert changes.commits.base_commit == reviewed_history.reviewed_commit


# %% the files read


def test_only_files_the_pull_request_changes_are_read_since_a_commit(
    reviewed_history: ReviewedHistory,
):
    """
    A file only the base branch changed is not part of the pull request, so GitHub could
    not mark it viewed.
    """
    changes = reviewed_history.read(
        start=CommitStart(reference=reviewed_history.reviewed_commit.object_hash)
    )
    assert [file.path for file in changes.files] == [
        PurePosixPath("greeting.py"),
        PurePosixPath("numbers.py"),
        PurePosixPath("service/errors.py"),
        PurePosixPath("service/requests.py"),
        PurePosixPath("settings.py"),
        PurePosixPath("text/words.py"),
    ]
