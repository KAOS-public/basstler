"""
Tests for the promotion button of an item's card: when it links to the upstream's
prefilled pull request form, and when it is disabled and why.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

import pytest

from basstler.git.branch import Branch
from basstler.github.constants import MergeableState
from basstler.github.pull_request_state import (
    ForkLineage,
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.maintenance.promotion import PromotionSummary
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.structure import Item, Plan, Track, Wave
from basstler.plan_site.cards import PromotionAttribute
from basstler.plan_site.plan_page import PlanPage
from basstler.stack.promotability import PromotionBlocker
from basstler.stack.promotion_link import PromotionLink, PromotionTarget
from basstler_testing.constants.stack import StackLabel
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .plan_page_builders import STYLESHEET_URL, item

# %% a fork with one item


FORK = Repository(owner="a-fork-owner", name="a-fork")
"""
The repository the plan's pull requests are in, a fork.
"""

LINEAGE = ForkLineage(
    upstream_repository=Repository(owner="an-upstream-owner", name="a-project"),
    upstream_default_branch="trunk",
    fork_default_branch="main",
)
"""
What :data:`FORK` was forked from.
"""

PARENT_BRANCH = "a-parent"
"""
A branch a pull request is stacked on.
"""


def a_ready_record(**changes) -> PullRequestRecord:
    """
    :param changes: The fields to set besides the defaults.
    :return: An open pull request out of draft on the fork's default branch, with
        passing checks.
    """
    fields = {
        "state": RestPullRequestState.OPEN,
        "draft": False,
        "base": LINEAGE.fork_default_branch,
        "title": "A title",
        "check_state": CombinedCheckState.SUCCESS,
    }
    return PullRequestRecord(**{**fields, **changes})


def a_page(
    record: PullRequestRecord,
    items: list[Item] | None = None,
    lineages: dict[str, ForkLineage] | None = None,
) -> PlanPage:
    """
    :param record: The live state of pull request 1, the plan's first item's.
    :param items: The plan's items, the first being the item under test.
    :param lineages: What each repository was forked from, or the fork's if omitted.
    :return: The page of a plan whose first item has pull request 1 in the fork.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository=str(FORK),
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=items or [item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
    )
    return PlanPage(
        stylesheet_url=STYLESHEET_URL,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={str(FORK): {"1": record}},
            fork_lineages={str(FORK): LINEAGE} if lineages is None else lineages,
        ),
    )


def promotion_of_first_item(page: PlanPage):
    """
    :param page: A page not yet rendered.
    :return: The first item's promotion button, once the page is rendered.
    """
    rendered = page.render()
    return rendered.cards_by_identifier[page.plan.items[0].identifier].promotion


# %% a plan handed over to someone else


def test_no_button_for_an_item_of_a_handed_over_plan():
    """
    The receiver contributes the plan's work, so its sender's page offers none of it.
    """
    page = a_page(a_ready_record())
    page.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert promotion_of_first_item(page) is None


# %% a promotable item


def test_a_promotable_item_links_to_the_prefilled_upstream_form():
    """
    A promotable item links to the prefilled upstream form.
    """
    page = a_page(a_ready_record())
    promotion = promotion_of_first_item(page)
    assert (
        promotion.url
        == PromotionLink.from_target(
            target=PromotionTarget(
                upstream_base=Branch(
                    repository=LINEAGE.upstream_repository,
                    name=LINEAGE.upstream_default_branch,
                ),
                fork=FORK,
            ),
            branch="a",
            title="A title",
            body=PromotionSummary().upstream_description(
                fork_pull_request_url=FORK.pull_request_url(number=1)
            ),
        ).url
    )
    assert promotion.blockers == []


def test_the_link_opens_in_a_new_tab():
    """
    The link opens in a new tab.
    """
    page = a_page(a_ready_record())
    html = page.render().html
    url = promotion_of_first_item(page).url
    assert f'href="{escape(url)}" target="_blank" rel="noopener"' in html


def test_the_button_is_labelled_contribute():
    """
    The button is labelled contribute.
    """
    promotion = promotion_of_first_item(a_page(a_ready_record()))
    assert promotion.label == "Contribute"


def test_the_link_names_the_upstream_repository_on_hover():
    """
    The link names the upstream repository on hover.
    """
    page = a_page(a_ready_record())
    assert (
        f'title="Open a pull request on {LINEAGE.upstream_repository}"'
        in page.render().html
    )


def test_a_pull_request_stacked_on_a_merged_item_is_promotable():
    """
    A pull request stacked on a merged item is promotable.
    """
    items = [
        item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
        item("parent", ItemStatus.DONE, pull_request_number=2),
    ]
    items[1].branch = PARENT_BRANCH
    page = a_page(a_ready_record(base=PARENT_BRANCH), items)
    page.live_pull_requests.pull_requests_by_repository[str(FORK)]["2"] = (
        a_ready_record(
            state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
        )
    )
    assert promotion_of_first_item(page).blockers == []


# %% a disabled button


@pytest.mark.parametrize(
    ("record", "blocker"),
    [
        (a_ready_record(draft=True), PromotionBlocker.DRAFT),
        (
            a_ready_record(check_state=CombinedCheckState.FAILURE),
            PromotionBlocker.CHECKS_FAILED,
        ),
        (
            a_ready_record(labels=[StackLabel.NEEDS_RESOLUTION.value]),
            PromotionBlocker.WITHHELD,
        ),
        (
            a_ready_record(upstream_link="https://example.org/pull/1"),
            PromotionBlocker.IN_REVIEW,
        ),
        (a_ready_record(base=PARENT_BRANCH), PromotionBlocker.PARENT_NOT_LANDED),
    ],
)
def test_a_pull_request_that_may_not_be_promoted_gets_a_disabled_button(
    record, blocker
):
    """
    A pull request that may not be promoted gets a disabled button.
    """
    page = a_page(record)
    promotion = promotion_of_first_item(page)
    assert promotion.url is None
    assert promotion.blockers == [blocker]
    assert f'title="{escape(blocker.value)}"' in page.render().html


def test_a_branch_merged_in_another_repository_does_not_land_the_base():
    """
    A merged item in another repository does not land the branch of the same name a pull
    request is stacked on.
    """
    child = item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)
    namesake = item(PARENT_BRANCH, ItemStatus.DONE, pull_request_number=2)
    another_repository = Repository(owner="another-owner", name="another-project")
    namesake.repository = str(another_repository)
    record = a_ready_record(base=PARENT_BRANCH)
    source = RecordedPullRequestSource(
        records={
            PullRequestReference(repository=FORK, number=1): record,
            PullRequestReference(
                repository=another_repository, number=2
            ): a_ready_record(
                state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
            ),
        },
        fork_lineages={FORK: LINEAGE},
    )
    page = a_page(record, [child, namesake])
    page.live_pull_requests = source.live_pull_requests_of(
        references=list(source.records)
    )
    promotion = promotion_of_first_item(page)

    assert namesake.live_state is LiveState.MERGED
    assert promotion.blockers == [PromotionBlocker.PARENT_NOT_LANDED]


def test_a_branch_with_an_open_upstream_pull_request_is_in_review_without_a_link():
    """
    A branch with an open upstream pull request is in review without a link.
    """
    page = a_page(a_ready_record())
    page.live_pull_requests.upstream_pull_requests[str(FORK)] = {"a": 7}
    assert promotion_of_first_item(page).blockers == [PromotionBlocker.IN_REVIEW]


def test_a_branch_in_review_shows_no_other_blocker():
    """
    A branch in review shows no other blocker.
    """
    page = a_page(
        a_ready_record(
            check_state=CombinedCheckState.FAILURE,
            labels=[StackLabel.NEEDS_RESOLUTION.value],
            base=PARENT_BRANCH,
        )
    )
    page.live_pull_requests.upstream_pull_requests[str(FORK)] = {"a": 7}
    assert promotion_of_first_item(page).blockers == [PromotionBlocker.IN_REVIEW]


def test_the_reason_a_button_is_disabled_is_visible_without_hovering():
    """
    The reason a button is disabled is visible without hovering.
    """
    page = a_page(a_ready_record(draft=True))
    reason = escape(PromotionBlocker.DRAFT.value)
    assert f'<span class="promote-reason">{reason}</span>' in page.render().html


# %% conflicts read from the pull request


@pytest.mark.parametrize(
    "mergeable_state",
    [state for state in MergeableState if state is not MergeableState.DIRTY],
)
def test_a_labelled_pull_request_that_no_longer_conflicts_is_promotable(
    mergeable_state: MergeableState,
):
    """
    A labelled pull request that no longer conflicts is promotable.
    """
    labelled = a_ready_record(
        labels=[StackLabel.NEEDS_RESOLUTION.value], mergeable_state=mergeable_state
    )
    expected = (
        [PromotionBlocker.WITHHELD] if mergeable_state is MergeableState.UNKNOWN else []
    )
    assert promotion_of_first_item(a_page(labelled)).blockers == expected


@pytest.mark.parametrize("labels", [[], [StackLabel.NEEDS_RESOLUTION.value]])
def test_a_pull_request_that_conflicts_is_withheld_with_or_without_the_label(
    labels: list[str],
):
    """
    A pull request that conflicts is withheld with or without the label.
    """
    conflicting = a_ready_record(labels=labels, mergeable_state=MergeableState.DIRTY)
    assert promotion_of_first_item(a_page(conflicting)).blockers == [
        PromotionBlocker.WITHHELD
    ]


# %% overriding failed checks


OVERRIDE_CHECKBOX = f'<input type="checkbox" {PromotionAttribute.CHECKS_OVERRIDE}'
"""
The start of the checkbox overriding failed checks, as the card renders it.
"""


def test_a_button_held_back_by_failed_checks_offers_the_override():
    """
    A button held back by failed checks offers the override.
    """
    page = a_page(a_ready_record(check_state=CombinedCheckState.FAILURE))
    assert OVERRIDE_CHECKBOX in page.render().html


def test_a_button_with_passing_checks_offers_no_override():
    """
    A button with passing checks offers no override.
    """
    page = a_page(a_ready_record(draft=True))
    assert OVERRIDE_CHECKBOX not in page.render().html


# %% no button


def test_a_pull_request_in_a_repository_that_is_not_a_fork_gets_no_button():
    """
    A pull request in a repository that is not a fork gets no button.
    """
    assert promotion_of_first_item(a_page(a_ready_record(), lineages={})) is None


def test_an_item_without_a_pull_request_gets_no_button():
    """
    An item without a pull request gets no button.
    """
    page = a_page(a_ready_record(), [item("a", ItemStatus.NOT_STARTED)])
    assert promotion_of_first_item(page) is None
