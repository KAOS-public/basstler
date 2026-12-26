"""
Tests for :mod:`basstler.plan_site.plan_page`: which items the page lists as next steps.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

import pytest

from basstler.github.pull_request_state import (
    LiveState,
    PullRequestRecord,
)
from basstler.github.states import RestPullRequestState
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.structure import Plan
from basstler.plan_site.plan_page import PlanPage
from basstler.recommender.dependent_items import DependentItems
from basstler_testing.manifest_builders import manifest_item, minimal_plan

from basstler_testing.fixture_plans import PLAN_UNDER_TEST_REPOSITORY

from .plan_page_builders import (
    item,
    make_renderer,
)

# %% ready to start and blocker may be cleared


def test_item_becomes_ready_to_start_once_all_dependencies_are_done():
    """
    Item becomes ready to start once all dependencies are done.
    """
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.ready_to_start == ["b"]


def test_blocked_item_with_partial_dependencies_done_is_recheck_candidate():
    """
    Blocked item with partial dependencies done is recheck candidate.
    """
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.BLOCKED),
        item("c", ItemStatus.BLOCKED, depends_on=["a", "b"]),
    ]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.blocker_maybe_cleared == ["c"]
    assert summary.ready_to_start == []


def test_blocked_item_with_every_dependency_done_is_recheck_not_ready_to_start():
    """
    Blocked item with every dependency done is recheck not ready to start.
    """
    # A blocked item stays blocked once its dependencies clear: it belongs under "blocker
    # may be cleared", never under "ready to start".
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.BLOCKED, depends_on=["a"]),
    ]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.blocker_maybe_cleared == ["b"]
    assert summary.ready_to_start == []


def test_item_becomes_ready_to_start_once_dependency_is_open_and_ready_for_review():
    """
    Item becomes ready to start once dependency is open and ready for review.
    """
    # Stacking a branch on a same-track dependency that's already open and
    # out of draft is this repo's normal workflow - waiting for a full merge
    # first would be stricter than how the stack is actually built.
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_start == ["b"]


def test_item_not_ready_to_start_while_dependency_is_still_a_draft():
    """
    Item not ready to start while dependency is still a draft.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_start == []


def test_not_started_item_with_partial_dependencies_is_neither_list():
    """
    Not started item with partial dependencies is neither list.
    """
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.BLOCKED),
        item("c", ItemStatus.NOT_STARTED, depends_on=["a", "b"]),
    ]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.ready_to_start == []
    assert summary.blocker_maybe_cleared == []


def test_dependency_free_not_started_item_is_ready_to_start():
    """
    Dependency free not started item is ready to start.
    """
    items = [item("a", ItemStatus.NOT_STARTED)]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.ready_to_start == ["a"]


def test_not_started_item_with_a_recorded_blocker_is_not_ready_to_start():
    """
    What it waits for is no plan item, so only its blocker says that it waits.
    """
    waiting = replace(
        item("a", ItemStatus.NOT_STARTED),
        blockers=["A release of a library that carries the fix."],
    )
    assert make_renderer([waiting]).render().overview.ready_to_start == []


@pytest.mark.parametrize("status", [ItemStatus.NOT_STARTED, ItemStatus.BLOCKED])
def test_item_only_its_blocker_holds_is_listed_with_that_blocker(status: ItemStatus):
    """
    Nothing suggests that its blocker cleared, so it is not listed as if something did.
    """
    blocker = "A release of a library that carries the fix."
    held = replace(item("a", status), blockers=[blocker])

    page = make_renderer([held]).render()

    assert page.overview.held_by_blocker == ["a"]
    assert page.overview.blocker_maybe_cleared == []
    assert f'<span class="next-reason">{blocker}</span>' in page.html


def test_a_blocked_item_without_a_recorded_blocker_is_listed_as_saying_none():
    """
    Its status alone holds it, and the list says that nothing records why.
    """
    page = make_renderer([item("a", ItemStatus.BLOCKED)]).render()
    assert page.overview.held_by_blocker == ["a"]
    assert '<span class="next-reason">no blocker is recorded</span>' in page.html


@pytest.mark.parametrize("status", [ItemStatus.NOT_STARTED, ItemStatus.BLOCKED])
def test_item_whose_blocker_may_be_cleared_is_not_listed_as_held(status: ItemStatus):
    """
    The hint that its blocker may be cleared is the news about it.
    """
    hinted = replace(
        item("b", status, depends_on=["a"]),
        blockers=["A release of a library that carries the fix."],
    )
    overview = make_renderer([item("a", ItemStatus.DONE), hinted]).render().overview
    assert overview.blocker_maybe_cleared == ["b"]
    assert overview.held_by_blocker == []


OPEN_PULL_REQUEST_NUMBER = 1
"""
The number of the one open pull request of :func:`page_of_an_item_waiting_on`.
"""


def page_of_an_item_waiting_on(
    dependency_status: ItemStatus, waiting_item: dict[str, Any]
) -> PlanPage:
    """
    :param dependency_status: The status of the one item ``waiting`` depends on, ``a``.
    :param waiting_item: What the manifest says of ``waiting`` besides.
    :return: The page of the plan holding the two.
    """
    plan = Plan.from_mapping(
        data=minimal_plan(
            items=[
                manifest_item("a", status=dependency_status.value),
                manifest_item("waiting", depends_on=["a"], **waiting_item),
            ]
        )
    )
    return make_renderer(
        plan.items,
        pull_requests_by_repository={
            PLAN_UNDER_TEST_REPOSITORY: {
                str(OPEN_PULL_REQUEST_NUMBER): PullRequestRecord(
                    state=RestPullRequestState.OPEN, draft=True
                )
            }
        },
    )


@pytest.mark.parametrize(
    ("waiting_item", "can_start"),
    [
        pytest.param({}, True, id="no blocker"),
        pytest.param({"blockers": ["", " "]}, True, id="only blank blockers"),
        pytest.param({"blockers": ["Which one?"]}, False, id="a blocker"),
        pytest.param(
            {"status": ItemStatus.BLOCKED.value}, False, id="blocked, saying nothing"
        ),
        pytest.param(
            {"status": ItemStatus.BLOCKED.value, "blockers": [" "]},
            False,
            id="blocked, with a blank blocker",
        ),
        pytest.param(
            {"pull_request_number": OPEN_PULL_REQUEST_NUMBER},
            False,
            id="an open pull request",
        ),
    ],
)
def test_the_items_counted_to_start_once_a_task_lands_are_those_ready_after_it(
    waiting_item: dict[str, Any], can_start: bool
):
    """
    ``waiting`` depends on ``a`` alone, so it is counted before exactly when the page
    lists it after.
    """
    before = page_of_an_item_waiting_on(ItemStatus.NOT_STARTED, waiting_item)
    before.render()
    dependents = DependentItems.from_plans(plans=[DependencyResolver(plan=before.plan)])
    freed_item_count = dependents.count_items_freed_by(
        plan=before.plan, item=before.plan.items_by_identifier["a"]
    )
    after = page_of_an_item_waiting_on(ItemStatus.DONE, waiting_item).render()

    assert freed_item_count == int(can_start)
    assert len(after.overview.ready_to_start) == int(can_start)


@pytest.mark.parametrize("draft", [True, False])
def test_not_started_item_with_an_open_pull_request_is_listed_to_fix(draft: bool):
    """
    It is no longer ready to start, so the list says what its manifest gets wrong.
    """
    page = make_renderer(
        [item("a", ItemStatus.NOT_STARTED, pull_request_number=1)],
        pull_requests_by_repository={
            PLAN_UNDER_TEST_REPOSITORY: {
                "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=draft)
            }
        },
    ).render()

    next_steps = page.html.partition('id="next-steps-card"')[2]
    next_steps = next_steps.partition("</section>")[0]
    assert "<h2>Fix the manifest (1)</h2>" in next_steps
    assert (
        '<span class="next-reason">marked not started, but pull request #1 is open</span>'
        in next_steps
    )
    assert page.overview.ready_to_start == []


def test_no_item_of_a_handed_over_plan_is_ready_to_start():
    """
    The receiver starts the plan's items, so its sender's page lists none.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert renderer.render().overview.ready_to_start == []


def test_no_blocker_of_a_handed_over_plan_may_be_cleared():
    """
    The receiver unblocks the plan's items, so its sender's page lists none.
    """
    renderer = make_renderer(
        [
            item("a", ItemStatus.DONE),
            item("b", ItemStatus.BLOCKED),
            item("c", ItemStatus.BLOCKED, depends_on=["a", "b"]),
        ]
    )
    renderer.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert renderer.render().overview.blocker_maybe_cleared == []


def test_dependency_free_blocked_item_is_neither_list():
    """
    Dependency free blocked item is neither list.
    """
    items = [item("a", ItemStatus.BLOCKED)]
    renderer = make_renderer(items)
    summary = renderer.render().overview
    assert summary.ready_to_start == []
    assert summary.blocker_maybe_cleared == []


# %% ready to review


def test_needs_review_true_for_an_open_draft_pull_request():
    """
    Needs review true for an open draft pull request.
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
    renderer.render()
    assert renderer.plan.items[0].needs_review


def test_needs_review_false_once_marked_ready_for_review():
    """
    Needs review false once marked ready for review.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    renderer.render()
    assert not renderer.plan.items[0].needs_review


def test_needs_review_false_with_no_pull_request():
    """
    Needs review false with no pull request.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    renderer.render()
    assert not renderer.plan.items[0].needs_review


def test_needs_review_false_for_a_deferred_item_with_an_open_draft_pull_request():
    """
    Needs review false for a deferred item with an open draft pull request.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.DEFERRED, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    renderer.render()
    assert not renderer.plan.items[0].needs_review


def test_has_open_pull_request_true_for_draft_and_ready():
    """
    Has open pull request true for draft and ready.
    """
    draft_item = item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)
    draft_item.live_state = LiveState.OPEN_DRAFT
    ready_item = item("b", ItemStatus.IN_PROGRESS, pull_request_number=2)
    ready_item.live_state = LiveState.OPEN_READY
    assert draft_item.has_open_pull_request
    assert ready_item.has_open_pull_request


def test_has_open_pull_request_false_when_merged_or_absent():
    """
    Has open pull request false when merged or absent.
    """
    merged_item = item("a", ItemStatus.DONE, pull_request_number=1)
    merged_item.live_state = LiveState.MERGED
    no_pull_request_item = item("b", ItemStatus.NOT_STARTED)
    assert not merged_item.has_open_pull_request
    assert not no_pull_request_item.has_open_pull_request


def test_item_with_no_dependency_and_draft_pull_request_is_ready_to_review():
    """
    Item with no dependency and draft pull request is ready to review.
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
    assert summary.ready_to_review == ["a"]


def test_blocked_item_with_draft_pull_request_is_not_ready_to_review():
    """
    Blocked item with draft pull request is not ready to review.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.BLOCKED, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == []


def test_not_started_item_with_a_blocker_and_a_draft_pull_request_is_not_ready_to_review():
    """
    Its blocker holds it whatever its manifest's status still says, so its draft is not
    offered for review.
    """
    held = replace(
        item("a", ItemStatus.NOT_STARTED, pull_request_number=1),
        blockers=["A release of a library that carries the fix."],
    )
    overview = (
        make_renderer(
            [held],
            pull_requests_by_repository={
                PLAN_UNDER_TEST_REPOSITORY: {
                    "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
                }
            },
        )
        .render()
        .overview
    )
    assert overview.held_by_blocker == ["a"]
    assert overview.ready_to_review == []


def test_deferred_item_with_draft_pull_request_is_not_ready_to_review():
    """
    Deferred item with draft pull request is not ready to review.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    renderer = make_renderer(
        [item("a", ItemStatus.DEFERRED, pull_request_number=1)],
        pull_requests_by_repository=pull_requests_by_repository,
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == []


def test_item_not_ready_to_review_while_dependency_has_no_pull_request():
    """
    Item not ready to review while dependency has no pull request.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    items = [
        item("a", ItemStatus.NOT_STARTED),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == []


def test_item_ready_to_review_once_dependency_has_an_open_pull_request():
    """
    Item ready to review once dependency has an open pull request.
    """
    # The dependency need not itself be past review - it just needs a pull
    # request open, so a whole reviewable stack can surface before its base merges.
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == ["a", "b"]


def test_item_ready_to_review_once_its_dependency_has_merged():
    """
    Item ready to review once its dependency has merged.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(
                state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
            ),
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
        }
    }
    items = [
        item("a", ItemStatus.DONE, pull_request_number=1),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == ["b"]


def test_item_ready_to_review_when_its_dependency_is_done_without_a_pull_request():
    """
    Item ready to review when its dependency is done without a pull request.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    items = [
        item("a", ItemStatus.DONE),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == ["b"]


def test_item_not_ready_to_review_while_its_dependency_is_closed_unmerged():
    """
    Item not ready to review while its dependency is closed unmerged.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.CLOSED),
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
        }
    }
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("b", ItemStatus.IN_PROGRESS, pull_request_number=2, depends_on=["a"]),
    ]
    renderer = make_renderer(
        items, pull_requests_by_repository=pull_requests_by_repository
    )
    summary = renderer.render().overview
    assert summary.ready_to_review == []
