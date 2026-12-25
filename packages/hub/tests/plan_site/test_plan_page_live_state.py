"""
Tests for :mod:`basstler.plan_site.item_classifier`: what each item's live pull request
state and drift come to.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from basstler.github.pull_request_state import (
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference
from basstler.github.states import RestPullRequestState
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.model import HandoverRecord, ItemStatus

from basstler_testing.fixture_plans import PLAN_UNDER_TEST_REPOSITORY
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .plan_page_builders import (
    item,
    make_renderer,
)

# %% live state and drift


def test_two_items_on_one_pull_request_find_it_under_two_spellings():
    """
    Items that name one repository in different letter case and track the same pull
    request both show its live state.
    """
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=1),
    ]
    items[1].repository = str(PLAN_UNDER_TEST_REPOSITORY).upper()
    renderer = make_renderer(items)
    source = RecordedPullRequestSource(
        records={
            PullRequestReference(
                repository=PLAN_UNDER_TEST_REPOSITORY, number=1
            ): PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    )
    renderer.live_pull_requests = source.live_pull_requests_of(
        references=DependencyResolver(plan=renderer.plan).pull_request_references
    )
    renderer.render()
    assert [each.live_state for each in renderer.plan.items] == [
        LiveState.OPEN_DRAFT,
        LiveState.OPEN_DRAFT,
    ]


def test_item_with_no_pull_request_has_no_pull_request_live_state_and_no_drift():
    """
    Item with no pull request has no pull request live state and no drift.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    summary = renderer.render().overview
    assert renderer.plan.items[0].live_state is LiveState.NO_PULL_REQUEST
    assert summary.drift_items == []


def test_merged_pull_request_shows_a_not_started_item_as_done_without_drift():
    """
    Merged pull request shows a not started item as done without drift.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(
                state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
            )
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.NOT_STARTED, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert renderer.plan.items[0].live_state is LiveState.MERGED
    assert renderer.plan.items[0].status is ItemStatus.DONE
    assert summary.drift_items == []


def test_merged_item_counts_as_done():
    """
    Merged item counts as done.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(
                state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
            )
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.status_counts[ItemStatus.DONE] == 1
    assert summary.status_counts[ItemStatus.IN_PROGRESS] == 0


def test_closed_pull_request_with_merged_label_is_merged_not_closed_unmerged():
    """
    Closed pull request with merged label is merged not closed unmerged.
    """
    # merged_at is unset here on purpose - this is the out-of-band-merge case
    # PullRequestRecord.was_merged exists for.
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.CLOSED, labels=["merged"])
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert renderer.plan.items[0].live_state is LiveState.MERGED
    assert summary.drift_items == []


def test_open_pull_request_marks_done_item_as_drifted():
    """
    Open pull request marks done item as drifted.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.DONE, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.drift_items == ["a"]


@pytest.mark.parametrize("draft", [True, False])
@pytest.mark.parametrize(
    ("status", "is_drifted"),
    [
        (ItemStatus.NOT_STARTED, True),
        (ItemStatus.IN_PROGRESS, False),
        (ItemStatus.BLOCKED, False),
        (ItemStatus.DEFERRED, False),
    ],
)
def test_open_pull_request_marks_not_started_item_as_drifted(
    status: ItemStatus, is_drifted: bool, draft: bool
):
    """
    Work under way can be blocked or put off, but no longer not started.
    """
    renderer = make_renderer(
        [item("a", status, pull_request_number=1)],
        pull_requests_by_repository={
            PLAN_UNDER_TEST_REPOSITORY: {
                "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=draft)
            }
        },
    )
    assert renderer.render().overview.drift_items == (["a"] if is_drifted else [])


def test_a_handed_over_plans_open_pull_request_is_not_drift():
    """
    The receiver acts on the plan's items, so its sender's page asks for no fix.
    """
    renderer = make_renderer(
        [item("a", ItemStatus.NOT_STARTED, pull_request_number=1)],
        pull_requests_by_repository={
            PLAN_UNDER_TEST_REPOSITORY: {
                "1": PullRequestRecord(state=RestPullRequestState.OPEN)
            }
        },
    )
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert renderer.render().overview.drift_items == []


def test_pull_request_missing_from_live_data_is_not_found_and_drifted():
    """
    Pull request missing from live data is not found and drifted.
    """
    renderer = make_renderer(
        [item("a", ItemStatus.NOT_STARTED, pull_request_number=999)]
    )
    summary = renderer.render().overview
    assert renderer.plan.items[0].live_state is LiveState.NOT_FOUND
    assert summary.drift_items == ["a"]


def test_closed_unmerged_pull_request_marks_done_item_as_drifted():
    """
    Closed unmerged pull request marks done item as drifted.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.CLOSED)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.DONE, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert renderer.plan.items[0].live_state is LiveState.CLOSED_UNMERGED
    assert summary.drift_items == ["a"]


@pytest.mark.parametrize("status", [ItemStatus.IN_PROGRESS, ItemStatus.BLOCKED])
def test_closed_unmerged_pull_request_marks_in_progress_or_blocked_item_as_drifted(
    status,
):
    """
    Closed unmerged pull request marks in progress or blocked item as drifted.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.CLOSED)
        }
    }
    renderer = make_renderer(
        [item("a", status, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.drift_items == ["a"]


def test_matching_status_and_live_state_is_not_drifted():
    """
    Matching status and live state is not drifted.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.drift_items == []


def test_a_handed_over_plans_closed_pull_request_is_not_drift():
    """
    The handover closes the sender's pull requests, so their page asks for no fix.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.CLOSED)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    summary = renderer.render().overview
    assert summary.drift_items == []
