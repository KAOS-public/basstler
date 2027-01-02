"""
Tests for the promotion button of an item's card: when it links to the upstream's
prefilled pull request form, and when it is disabled and why.
"""

from __future__ import annotations

from basstler.github.pull_request_ends import PullRequestText
import json
from datetime import datetime
from html import escape
from http import HTTPStatus

import pytest

from basstler.git.branch import Branch
from basstler.github.constants import MergeableState
from basstler.github.pull_request_record import PullRequestField
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import (
    ForkLineage,
    LivePullRequests,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import PullRequestListState
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.maintenance.promotion import PromotionSummary
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.structure import Item, Plan, Track, Wave
from basstler.plan_site.cards import PromotionAttribute
from basstler.plan_site.plan_page import PlanPage
from basstler.recommender.task_source import PullRequestStageSource, RepositoryWork
from basstler.recommender.work_task import (
    PullRequestStage,
    ReadyButUntested,
    ReadyToMerge,
    ReadyToPromote,
    WaitingReason,
)
from basstler.stack.promotability import PromotionBlocker
from basstler.stack.promotion_link import PromotionLink, PromotionTarget
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import StackLabel
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID
from basstler_testing.github.pull_request_api import api_pull_request, listing_path
from basstler_testing.github.recorded_client import RecordedGitHubClient

from .plan_page_builders import SampleSiteAssets, item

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
    lineages: dict[Repository, ForkLineage] | None = None,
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
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={FORK: {"1": record}},
            fork_lineages={FORK: LINEAGE} if lineages is None else lineages,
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
            text=PullRequestText(
                title="A title",
                body=PromotionSummary().upstream_description(
                    fork_pull_request_url=FORK.pull_request_url(number=1)
                ),
            ),
        ).url
    )
    assert promotion.blockers == ()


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
    page.live_pull_requests.pull_requests_by_repository[FORK]["2"] = a_ready_record(
        state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
    )
    assert promotion_of_first_item(page).blockers == ()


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
    assert promotion.blockers == (blocker,)
    assert f'title="{escape(blocker.value)}"' in page.render().html


def test_a_branch_with_an_open_upstream_pull_request_is_in_review_without_a_link():
    """
    A branch with an open upstream pull request is in review without a link.
    """
    page = a_page(a_ready_record())
    page.live_pull_requests.upstream_pull_requests[FORK] = {"a": 7}
    assert promotion_of_first_item(page).blockers == (PromotionBlocker.IN_REVIEW,)


def test_an_item_spelling_the_fork_in_another_case_is_found_in_review():
    """
    An item naming the fork in other letter case has its branch's upstream pull request.
    """
    an_item = item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)
    an_item.repository = str(FORK).upper()
    page = a_page(a_ready_record(), [an_item])
    page.live_pull_requests.upstream_pull_requests[FORK] = {"a": 7}
    assert promotion_of_first_item(page).blockers == (PromotionBlocker.IN_REVIEW,)


@pytest.mark.parametrize(
    ("listed_branch", "is_under_review"), [("a", True), ("another-branch", False)]
)
def test_a_pull_request_the_upstream_lists_is_recorded_as_under_review(
    listed_branch: str, is_under_review: bool
):
    """
    Every later reader of the item's pull request knows what its button knows, before a
    maintenance pass links the upstream pull request.
    """
    page = a_page(a_ready_record())
    page.live_pull_requests.upstream_pull_requests[FORK] = {listed_branch: 7}
    page.render()

    [reviewed] = page.plan.items
    assert reviewed.pull_request_record.is_under_review_upstream is is_under_review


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
    page.live_pull_requests.upstream_pull_requests[FORK] = {"a": 7}
    assert promotion_of_first_item(page).blockers == (PromotionBlocker.IN_REVIEW,)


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
        (PromotionBlocker.WITHHELD,)
        if mergeable_state is MergeableState.UNKNOWN
        else ()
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
    assert promotion_of_first_item(a_page(conflicting)).blockers == (
        PromotionBlocker.WITHHELD,
    )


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


# %% what the ranking is told about the upstream


def a_page_read_from_github(
    details: DatasetLocation, readable_upstream: bool, check_state: CombinedCheckState
) -> PlanPage:
    """
    :param details: The repository's details, a fork's or not.
    :param readable_upstream: Whether GitHub lists the upstream's open pull requests,
        none of which was opened from the fork; it refuses to otherwise.
    :param check_state: The verdict over the pull request's checks.
    :return: The page of a plan whose one item's pull request, linked to no upstream
        one, has nothing but its checks to wait for.
    """
    reference = PullRequestReference(repository=FORK, number=1)
    record = api_pull_request(reference, {PullRequestField.REQUESTED_REVIEWERS: []})
    repository = json.loads(TextFile(path=details).read())
    pages = {listing_path(FORK): [[record]]}
    if readable_upstream:
        upstream = Repository.parse(text=repository["parent"]["full_name"])
        pages[listing_path(upstream, PullRequestListState.OPEN)] = [[]]
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={f"/{FORK.api_path}": repository},
            pages=pages,
            refusal=HTTPStatus.FORBIDDEN,
        ),
        reads_check_states=False,
    )
    page = a_page(a_ready_record())
    page.live_pull_requests = source.live_pull_requests_of(references=[reference])
    [read] = page.live_pull_requests.pull_requests_by_repository[FORK].values()
    read.check_state = check_state
    read.unresolved_review_thread_count = 0
    read.merges_into_default_branch = True
    return page


@pytest.mark.parametrize(
    ("check_state", "stage"),
    [
        (CombinedCheckState.SUCCESS, ReadyToMerge),
        (CombinedCheckState.NOT_REPORTED, ReadyButUntested),
    ],
)
@pytest.mark.parametrize(
    ("details", "readable_upstream", "waits"),
    [
        pytest.param(DatasetLocation.REPOSITORY_FORK, False, True, id="refused"),
        pytest.param(DatasetLocation.REPOSITORY_FORK, True, False, id="none open"),
        pytest.param(DatasetLocation.REPOSITORY_NOT_FORK, False, False, id="no fork"),
    ],
)
def test_only_a_fork_whose_upstream_is_refused_waits_for_it_to_be_read(
    details: DatasetLocation,
    readable_upstream: bool,
    waits: bool,
    check_state: CombinedCheckState,
    stage: type[PullRequestStage],
):
    """
    An upstream GitHub does not let the build read may hold an open pull request, unlike
    one it listed none for, which a fork's pull request is then to be opened on.
    """
    page = a_page_read_from_github(details, readable_upstream, check_state)
    page.render()
    work = RepositoryWork(repository=FORK, plans=(page.dependencies,))
    source = PullRequestStageSource()

    due = ReadyToPromote if details is DatasetLocation.REPOSITORY_FORK else stage
    assert [task.stage for task in source.tasks_in(work=work)] == (
        [] if waits else [due]
    )
    assert [waiting.reason for waiting in source.waiting_work_in(work=work)] == (
        [WaitingReason.UPSTREAM_UNREAD] if waits else []
    )


def test_the_promotion_button_is_the_same_whether_the_upstream_was_read_or_refused():
    """
    The button stays usable without a token that may read the upstream.
    """
    read, refused = (
        promotion_of_first_item(
            a_page_read_from_github(
                DatasetLocation.REPOSITORY_FORK,
                readable_upstream,
                CombinedCheckState.SUCCESS,
            )
        )
        for readable_upstream in (True, False)
    )

    assert read.blockers == ()
    assert refused == read
