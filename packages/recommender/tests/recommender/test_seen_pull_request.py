"""
Tests of how a pull request that was read stands, in words.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.recommender.seen_pull_request import OwnerTurn, SeenPullRequest
from basstler.recommender.work_task import TaskKind

from .ranked_work_builders import REPOSITORY


def seen(**fields: Any) -> SeenPullRequest:
    """
    :param fields: What was read of it.
    :return: An open pull request read so.
    """
    return SeenPullRequest(
        repository=REPOSITORY,
        number=12,
        read_at=datetime(2030, 1, 20, tzinfo=UTC),
        **{"state": RestPullRequestState.OPEN, **fields},
    )


# %% its state


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"is_draft": True}, "open, a draft, checks not read"),
        (
            {"unsent_comment_count": 9, "checks": CombinedCheckState.SUCCESS},
            "open, 9 comments of yours not sent yet, checks passed",
        ),
        (
            {"checks": CombinedCheckState.FAILURE, "conflicts_with_base": True},
            "open, checks failed, conflicts with its base",
        ),
        (
            {"was_merged": True, "merged_on": date(2030, 1, 3)},
            "merged on 3 January",
        ),
        ({"state": RestPullRequestState.CLOSED}, "closed without a merge"),
        (
            {"open_thread_count": 7},
            "open, 7 open conversations, checks not read",
        ),
        (
            {"open_thread_count": None},
            "open, its open conversations could not be read, checks not read",
        ),
    ],
)
def test_the_words_name_only_what_was_read(fields: dict[str, Any], text: str) -> None:
    """
    What was not read is said to be so or left out.
    """
    assert seen(**fields).state_text_on(day=date(2030, 1, 21)) == text


# %% what it needs


@pytest.mark.parametrize(
    ("fields", "kind", "why", "step"),
    [
        (
            {"unsent_comment_count": 2, "open_thread_count": 1},
            TaskKind.REVIEW,
            "you wrote 2 comments on pull request #12 and did not send them",
            "Send the 2 comments you wrote already: open the changes on GitHub and "
            "finish your review.",
        ),
        (
            {"open_thread_count": 7, "conflicts_with_base": True},
            TaskKind.BUILD,
            "7 open conversations of the review of pull request #12 wait for an answer",
            "Start a session with this command: it answers the 7 open conversations of "
            "the review.",
        ),
        (
            {
                "open_thread_count": 7,
                "conflicts_with_base": True,
                "owner_turn": OwnerTurn.CONVERSATIONS_ANSWERED,
            },
            TaskKind.REVIEW,
            "every open conversation of the review of pull request #12 was answered and "
            "waits for you",
            "Read the answers on GitHub, resolve each conversation that is settled and "
            "answer the others.",
        ),
        (
            {
                "open_thread_count": 2,
                "checks": CombinedCheckState.FAILURE,
                "owner_turn": OwnerTurn.REVIEW_REQUESTED,
            },
            TaskKind.REVIEW,
            "pull request #12 waits for your review",
            "Read the change on GitHub, write what you see and send the review.",
        ),
        (
            {"conflicts_with_base": True, "checks": CombinedCheckState.FAILURE},
            TaskKind.BUILD,
            "pull request #12 conflicts with its base",
            "Start a session with this command: it mends the pull request.",
        ),
        (
            {"checks": CombinedCheckState.FAILURE},
            TaskKind.BUILD,
            "the checks of pull request #12 fail",
            "Start a session with this command: it mends the pull request.",
        ),
        (
            {"is_draft": True},
            TaskKind.REVIEW,
            "pull request #12 waits for your review",
            "Read the change on GitHub, write what you see and send the review.",
        ),
    ],
)
def test_what_a_pull_request_needs_is_told_the_same_everywhere(
    fields: dict[str, Any], kind: TaskKind, why: str, step: str
) -> None:
    """
    The kind of the work, why it can be done and its first step follow from one state.
    """
    pull_request = seen(**fields)

    assert (
        pull_request.needed_task_kind,
        pull_request.actionable_because,
        pull_request.first_step,
    ) == (kind, why, step)


@pytest.mark.parametrize(
    ("fields", "kind", "waits_for_others"),
    [
        ({"open_thread_count": 1}, TaskKind.REVIEW, True),
        ({}, TaskKind.REVIEW, True),
        ({"checks": CombinedCheckState.FAILURE}, TaskKind.BUILD, False),
        ({"unsent_comment_count": 2}, TaskKind.REVIEW, False),
    ],
    ids=["a conversation", "a review", "failed checks", "comments not sent"],
)
def test_a_colleagues_turn_is_nothing_for_the_owner(
    fields: dict[str, Any], kind: TaskKind, waits_for_others: bool
) -> None:
    """
    Unless something else of it is theirs or a session's to do.
    """
    pull_request = seen(is_colleagues_turn=True, **fields)

    assert pull_request.needed_task_kind is kind
    assert pull_request.waits_for_others is waits_for_others
