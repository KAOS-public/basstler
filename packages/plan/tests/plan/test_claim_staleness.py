"""
Tests for :mod:`basstler.plan.claim_staleness`: whether a claim's holder still shows
signs of life.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from basstler.git.branch import Branch
from basstler.plan.claim_staleness import ClaimLife, ClaimStaleness
from basstler.plan.model import ManifestKey, PlanManifest
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.manifest_builders import ITEM_CLAIM, manifest_item, minimal_plan

# %% a claimed item and what GitHub says of it

BRANCH_COMMITTED_TO: dict[str, Any] = json.loads(
    TextFile(DatasetLocation.BRANCH_COMMITTED_TO).read()
)
"""
The claimed item's branch, last committed to on 2 December 2026 at 10:00 UTC.
"""

ONE_COMMENT: list[Any] = json.loads(TextFile(DatasetLocation.ONE_COMMENT).read())
"""
A listing of comments holding one comment.
"""

PULL_REQUEST_NUMBER = 7
"""
The claimed item's pull request.
"""


def claimed_plan(**overrides: Any) -> PlanManifest:
    """
    :param overrides: Further keys of the claimed item, as :func:`manifest_item` takes
        them.
    :return: A plan of one item, ``a``, held by :data:`ITEM_CLAIM`.
    """
    return PlanManifest(
        minimal_plan(
            items=[manifest_item("a", claim=ITEM_CLAIM.manifest_entry, **overrides)]
        )
    )


def staleness_at(checked_at: datetime, **answers: Any) -> ClaimStaleness:
    """
    :param checked_at: When the claim is checked.
    :param answers: The body each path GitHub answers is answered with.
    :return: The check, reading a GitHub that answers only those paths.
    """
    return ClaimStaleness(
        client=PathAnsweringClient(answers=dict(answers)), checked_at=checked_at
    )


def life_of(plan: PlanManifest, staleness: ClaimStaleness) -> ClaimLife:
    """
    :return: The life of the claim on *plan*'s one item.
    """
    return staleness.state_of(plan, plan.items[0]).life


AFTER_THE_COMMIT = datetime(2026, 12, 3, 9, tzinfo=UTC)
"""
Within a day of the branch's last commit, more than a day after the claim's renewal.
"""

LONG_AFTER = datetime(2026, 12, 9, 9, tzinfo=UTC)
"""
More than a day after the claim's renewal and the branch's last commit.
"""


def branch_path(plan: PlanManifest) -> str:
    """
    :return: The path of the branch of *plan*'s one item.
    """
    repository = plan.default_repository
    return repository.branch_path(Branch(repository, plan.items[0].branch))


# %% the renewal


def test_a_claim_renewed_within_the_time_is_live_without_reading_github():
    plan = claimed_plan()
    staleness = staleness_at(ITEM_CLAIM.renewed_at + timedelta(hours=23))

    assert life_of(plan, staleness) is ClaimLife.LIVE


def test_the_plan_sets_how_long_a_claim_lives_without_a_sign_of_life():
    plan = PlanManifest(
        {**claimed_plan().content, ManifestKey.CLAIM_STALE_AFTER_HOURS.key: 48}
    )
    staleness = staleness_at(ITEM_CLAIM.renewed_at + timedelta(hours=30))

    assert life_of(plan, staleness) is ClaimLife.LIVE


def test_a_claim_on_an_item_with_no_branch_or_pull_request_goes_stale():
    plan = claimed_plan(branch=None)

    assert life_of(plan, staleness_at(LONG_AFTER)) is ClaimLife.STALE


# %% the branch


@pytest.mark.parametrize(
    ("checked_at", "life"),
    [(AFTER_THE_COMMIT, ClaimLife.LIVE), (LONG_AFTER, ClaimLife.STALE)],
    ids=["committed to within the time", "committed to before it"],
)
def test_a_commit_on_the_items_branch_is_a_sign_of_life(
    checked_at: datetime, life: ClaimLife
):
    plan = claimed_plan()
    staleness = staleness_at(checked_at, **{branch_path(plan): BRANCH_COMMITTED_TO})

    assert life_of(plan, staleness) is life


def test_a_branch_not_pushed_to_a_readable_repository_shows_no_sign_of_life():
    plan = claimed_plan()
    staleness = staleness_at(LONG_AFTER, **{plan.default_repository.api_path: {}})

    assert life_of(plan, staleness) is ClaimLife.STALE


def test_a_branch_github_does_not_answer_for_leaves_the_claim_not_checked():
    plan = claimed_plan()

    assert life_of(plan, staleness_at(LONG_AFTER)) is ClaimLife.NOT_CHECKED


# %% the pull request's comments


def comment_paths(plan: PlanManifest, since: datetime) -> list[str]:
    """
    :return: The paths listing the comments on *plan*'s one item's pull request since
        *since*, its conversation first.
    """
    repository = plan.default_repository
    return [
        repository.issue_comments_since_path(PULL_REQUEST_NUMBER, since),
        repository.review_comments_since_path(PULL_REQUEST_NUMBER, since),
    ]


@pytest.mark.parametrize(
    "commented", [0, 1], ids=["in the conversation", "on the code"]
)
def test_a_comment_on_the_items_pull_request_is_a_sign_of_life(commented: int):
    plan = claimed_plan(branch=None, pull_request_number=PULL_REQUEST_NUMBER)
    paths = comment_paths(plan, LONG_AFTER - timedelta(hours=24))
    answers = {
        path: ONE_COMMENT if i == commented else [] for i, path in enumerate(paths)
    }

    assert life_of(plan, staleness_at(LONG_AFTER, **answers)) is ClaimLife.LIVE


def test_a_pull_request_with_no_comment_within_the_time_shows_no_sign_of_life():
    plan = claimed_plan(branch=None, pull_request_number=PULL_REQUEST_NUMBER)
    paths = comment_paths(plan, LONG_AFTER - timedelta(hours=24))

    staleness = staleness_at(LONG_AFTER, **{path: [] for path in paths})

    assert life_of(plan, staleness) is ClaimLife.STALE


def test_comments_github_does_not_answer_for_leave_the_claim_not_checked():
    plan = claimed_plan(branch=None, pull_request_number=PULL_REQUEST_NUMBER)

    assert life_of(plan, staleness_at(LONG_AFTER)) is ClaimLife.NOT_CHECKED
