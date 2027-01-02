"""
Tests for :mod:`basstler.plan_site.item_classifier`: an item on a repository the build
cannot read, and the base a pull request is stacked on.
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus

import pytest

from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_source import READ_ACCESS_STATUSES
from basstler.github.pull_request_state import LivePullRequests, LiveState
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.model import ItemStatus
from basstler.plan_site.__main__ import PlanSource
from basstler.plan_site.item_classifier import ItemClassifier
from basstler.plan.structure import Item, Plan
from basstler.plan_site.plan_page import PlanPage
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.stack.promotability import PromotionBlocker

from basstler_testing.constants.site import SitePlan
from basstler_testing.github.pull_request_api import rate_limited, refusal
from basstler_testing.plan.first_plan import ELSEWHERE_PULL_REQUEST
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .plan_page_builders import SampleSiteAssets, item
from .test_plan_page_promotion import (
    FORK,
    LINEAGE,
    PARENT_BRANCH,
    a_page,
    a_ready_record,
    promotion_of_first_item,
)

# %% the warning an item on an unreadable repository shows


@pytest.mark.parametrize("status", sorted(READ_ACCESS_STATUSES))
def test_an_access_warning_for_a_repository_not_granted_names_the_read_token(
    status: HTTPStatus,
):
    """
    An access warning for a repository not granted names the read token.
    """
    warning = ItemClassifier.access_warning_of(
        repository=ELSEWHERE_PULL_REQUEST.repository,
        refusal=refusal(ELSEWHERE_PULL_REQUEST.repository, status),
    )
    assert PlanSiteSecret.private_repository_correction in warning


def test_an_access_warning_says_why_the_repository_cannot_be_read():
    """
    An access warning says why the repository cannot be read.
    """
    failure = refusal(ELSEWHERE_PULL_REQUEST.repository, HTTPStatus.NOT_FOUND)
    warning = ItemClassifier.access_warning_of(
        repository=ELSEWHERE_PULL_REQUEST.repository, refusal=failure
    )
    assert failure.error_message() in warning


# %% classifying an item on an unreadable repository


def item_on_an_unreadable_repository(
    failure: GitHubRequestFailed | None = None,
) -> Item:
    """
    :param failure: Why the repository was not read, a refused access when none.
    :return: The first plan's item on a repository other than its default, after its
        page is rendered with that repository unreadable.
    """
    plan = Plan.from_mapping(
        data=PlanSource.from_directory(directory=SitePlan.FIRST.directory).manifest
    )
    PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            read_failures={
                ELSEWHERE_PULL_REQUEST.repository: failure
                or refusal(ELSEWHERE_PULL_REQUEST.repository, HTTPStatus.NOT_FOUND)
            }
        ),
    ).render()
    return next(item for item in plan.items if item.repository is not None)


def test_an_item_on_a_repository_the_build_cannot_read_is_classified_so():
    """
    An item on a repository the build cannot read is classified so.
    """
    assert (
        item_on_an_unreadable_repository().live_state is LiveState.REPOSITORY_UNREADABLE
    )


def test_an_item_on_a_repository_the_build_cannot_read_is_not_reported_as_drift():
    """
    An item on a repository the build cannot read is not reported as drift.
    """
    assert item_on_an_unreadable_repository().drift_description is None


def test_an_item_met_by_the_rate_limit_is_shown_as_not_checked_with_when_to_try_again():
    """
    A token that is granted the repository is not asked for.
    """
    limit = rate_limited(ELSEWHERE_PULL_REQUEST.repository)

    item = item_on_an_unreadable_repository(failure=limit)

    assert item.live_state is LiveState.NOT_CHECKED
    assert limit.renewal_description in item.access_warning
    assert limit.suggest_correction() not in item.access_warning
    assert PlanSiteSecret.private_repository_correction not in item.access_warning


# %% the base a pull request is stacked on


@pytest.mark.parametrize(
    ("merged_in", "blockers"),
    [
        (
            Repository(owner="another-owner", name="another-project"),
            (PromotionBlocker.PARENT_NOT_LANDED,),
        ),
        (LINEAGE.upstream_repository, ()),
    ],
    ids=["another repository", "the upstream"],
)
def test_a_base_lands_with_an_item_merged_in_the_upstream_but_not_elsewhere(
    merged_in: Repository, blockers: tuple[PromotionBlocker, ...]
):
    """
    A branch a fork's pull request is stacked on has landed once it merged in the
    upstream, not once a branch of its name merged in an unrelated repository.
    """
    child = item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)
    parent = item(PARENT_BRANCH, ItemStatus.DONE, pull_request_number=2)
    parent.repository = str(merged_in)
    record = a_ready_record(base=PARENT_BRANCH)
    source = RecordedPullRequestSource(
        records={
            PullRequestReference(repository=FORK, number=1): record,
            PullRequestReference(repository=merged_in, number=2): a_ready_record(
                state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
            ),
        },
        fork_lineages={FORK: LINEAGE},
    )
    page = a_page(record, [child, parent])
    page.live_pull_requests = source.live_pull_requests_of(
        references=list(source.records)
    )
    promotion = promotion_of_first_item(page)

    assert parent.live_state is LiveState.MERGED
    assert promotion.blockers == blockers
