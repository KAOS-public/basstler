"""
Tests for the bodies GitHub's writes send: their own fields, under GitHub's keys,
without the target they are sent to.
"""

from __future__ import annotations

from typing import Any

import pytest

from basstler.github.client import GitHubWrite, HttpMethod
from basstler.github.issue import (
    ClosingReason,
    IssueClosing,
    IssueComment,
    IssueCommentEdit,
    IssueEvent,
    IssueEventKind,
    IssueReopening,
    IssueState,
    NewIssue,
)
from basstler.github.label import LabelReplacement, NewLabel, RepositoryLabel
from basstler.github.pull_request import NewPullRequest, PullRequestDescription
from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.github.file_proposal import NewBranch
from basstler.github.fork_sync import ForkFastForward
from basstler.github.repository import Repository
from basstler.github.workflow_run import WorkflowDispatch
from basstler.locations import WorkflowLocation

from basstler_testing.github.posts import SummaryAndDetailsPost

# %% the writes and the bodies GitHub reads from them

REPOSITORY = Repository(owner="example-owner", name="example-repo")
LABEL = RepositoryLabel("bug", "Something is broken")

FORK = Repository(owner="a-forker", name=REPOSITORY.name)
"""
A fork of :data:`REPOSITORY`, carrying a branch proposed to it.
"""

POST = SummaryAndDetailsPost(summary="a body")
"""
The post an issue and a comment are written with.
"""

WRITTEN_BODIES: list[tuple[GitHubWrite, dict[str, Any]]] = [
    (
        NewIssue(repository=REPOSITORY, title="a title", body=POST, labels=["bug"]),
        {"title": "a title", "body": POST.markdown, "labels": ["bug"]},
    ),
    (IssueComment(repository=REPOSITORY, number=1, body=POST), {"body": POST.markdown}),
    (
        IssueCommentEdit(repository=REPOSITORY, comment=7, body=POST),
        {"body": POST.markdown},
    ),
    (
        IssueClosing(
            repository=REPOSITORY, number=1, state_reason=ClosingReason.COMPLETED
        ),
        {"state": IssueState.CLOSED, "state_reason": ClosingReason.COMPLETED},
    ),
    (
        IssueClosing(repository=REPOSITORY, number=1),
        {"state": IssueState.CLOSED, "state_reason": None},
    ),
    (IssueReopening(repository=REPOSITORY, number=1), {"state": IssueState.OPEN}),
    (NewLabel(repository=REPOSITORY, label=LABEL), LABEL.to_json()),
    (
        LabelReplacement(repository=REPOSITORY, number=1, labels=["bug"]),
        {"labels": ["bug"]},
    ),
    (
        NewPullRequest(
            base=Branch(repository=REPOSITORY, name="main"),
            head=Branch(repository=REPOSITORY, name="feature"),
            title="a title",
        ),
        {
            "title": "a title",
            "head": "feature",
            "base": "main",
            "body": "",
            "draft": True,
        },
    ),
    (
        NewPullRequest(
            base=Branch(repository=REPOSITORY, name="main"),
            head=Branch(repository=FORK, name="feature"),
            title="a title",
        ),
        {
            "title": "a title",
            "head": f"{FORK.owner}:feature",
            "base": "main",
            "body": "",
            "draft": True,
        },
    ),
    (
        NewBranch(
            repository=REPOSITORY,
            branch=Branch(repository=REPOSITORY, name="feature"),
            start_commit="a-commit",
        ),
        {
            "ref": Branch(repository=REPOSITORY, name="feature").reference,
            "sha": "a-commit",
        },
    ),
    (
        ForkFastForward(
            repository=FORK,
            object_hash="a-commit",
            branch=Branch(repository=FORK, name="main"),
        ),
        {"sha": "a-commit"},
    ),
    (
        PullRequestDescription(repository=REPOSITORY, number=1, body="a description"),
        {"body": "a description"},
    ),
    (
        WorkflowDispatch(
            repository=REPOSITORY, workflow_path=WorkflowLocation.PLAN_SITE, ref="main"
        ),
        {"ref": "main"},
    ),
]


# %% bodies


@pytest.mark.parametrize(
    ("write", "body"),
    WRITTEN_BODIES,
    ids=[type(write).__name__ for write, _ in WRITTEN_BODIES],
)
def test_a_write_sends_its_own_fields_without_its_target(
    write: GitHubWrite, body: dict[str, Any]
):
    """
    A write sends its own fields without its target.
    """
    assert write.to_json() == body


# %% what happened to an issue


@pytest.mark.parametrize("commit", [None, GitCommit(object_hash="a" * 40)])
def test_an_event_names_the_commit_that_caused_it(commit: GitCommit | None):
    """
    GitHub names none where a person acted.
    """
    object_hash = None if commit is None else commit.object_hash

    event = IssueEvent.from_json(data={"event": "closed", "commit_id": object_hash})

    assert event == IssueEvent(kind=IssueEventKind.CLOSED, commit=commit)


def test_the_state_of_an_issue_is_changed_at_the_issue():
    """
    Closing and opening it again are changes of the same resource.
    """
    for write in (
        IssueClosing(repository=REPOSITORY, number=1),
        IssueReopening(repository=REPOSITORY, number=1),
    ):
        assert (write.method, write.path) == (
            HttpMethod.PATCH,
            REPOSITORY.issue_path(number=1),
        )
