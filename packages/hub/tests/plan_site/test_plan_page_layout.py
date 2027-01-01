"""
Tests for :mod:`basstler.plan_site.plan_page`: how the page lays out waves, tracks,
cards, links and counts.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_description import UpstreamPullRequestLink
from basstler.github.pull_request_state import (
    LivePullRequests,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.model import Deferral, HandoverRecord, ItemStatus
from basstler.plan.structure import Item, Plan, Track, Wave
from basstler.plan_site.cards import ItemCard, TrackSection
from basstler.plan_site.plan_page import PlanPage
from basstler_testing.fixture_plans import (
    PLAN_UNDER_TEST_ID,
    PLAN_UNDER_TEST_REPOSITORY,
    ForeignItemId,
    foreign_reference,
)
from basstler_testing.manifest_builders import ITEM_SOURCE

from .plan_page_builders import (
    SampleSiteAssets,
    a_renderer_carding_one_item,
    item,
    make_renderer,
)

# %% waves, tracks and cards


def test_render_wires_an_item_into_its_wave_and_track_sections():
    """
    Render wires an item into its wave and track sections.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.NOT_STARTED)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert "Wave One" in output
    assert "Track One" in output
    assert 'id="wave-wave-1"' in output


def test_render_shows_placeholder_for_a_track_with_no_items():
    """
    Render shows placeholder for a track with no items.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[
            Track(
                id="track-1",
                name="Empty Track",
                wave="wave-1",
                description="Nothing here yet.",
            )
        ],
        items=[],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert "Nothing here yet." in output


def test_render_links_the_upstream_pull_request_on_the_item_card():
    """
    Render links the upstream pull request on the item card.
    """
    link = UpstreamPullRequestLink(
        repository=Repository(owner="an-upstream-owner", name="a-project"), number=7
    )
    renderer = a_renderer_carding_one_item(
        PullRequestRecord(
            state=RestPullRequestState.OPEN, draft=True, upstream_link=link.url
        )
    )

    output = renderer.render().html

    assert renderer.plan.items[0].upstream_pull_request_url == link.url
    assert f'href="{link.url}"' in output


def test_render_leaves_an_item_without_an_upstream_pull_request_unlinked():
    """
    Render leaves an item without an upstream pull request unlinked.
    """
    renderer = a_renderer_carding_one_item(
        PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
    )

    output = renderer.render().html

    assert 'class="upstream-link"' not in output


def test_render_shows_pull_request_link_when_item_has_one():
    """
    Render shows pull request link when item has one.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "5": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.IN_PROGRESS, pull_request_number=5)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository
        ),
    )
    output = renderer.render().html
    assert 'href="https://github.com/owner/repo/pull/5"' in output
    assert "#5" in output


def test_render_shows_ready_to_review_section_last_in_the_sidebar():
    """
    Render shows ready to review section last in the sidebar.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "5": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[
            item("a", ItemStatus.IN_PROGRESS, pull_request_number=5),
            item("b", ItemStatus.DONE),
            item("c", ItemStatus.NOT_STARTED, depends_on=["b"]),
        ],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository
        ),
    )
    output = renderer.render().html
    assert output.index("Ready to review") > output.index("Ready to start")


def test_render_hides_done_items_by_default_with_a_sidebar_toggle():
    """
    Render hides done items by default with a sidebar toggle.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.DONE)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'id="plan-page"' in output
    assert 'class="page hide-done"' in output
    assert 'id="show-done-toggle"' in output


# %% a plan handed over to someone else


def test_a_handed_over_plans_masthead_names_the_receiver_and_links_the_pull_request():
    """
    The page stays, saying who continues the plan and where it was offered.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    record = HandoverRecord(
        receiver_login="receiver",
        pull_request_url="https://github.com/receiver/repo/pull/31",
    )
    renderer.plan.handover_record = record

    output = renderer.render().html

    assert (
        f'<p class="meta-line"><a href="{record.url}">{record.label}</a></p>' in output
    )


def test_a_plan_handed_over_without_a_pull_request_names_only_the_receiver():
    """
    A plan exported, or handed over by hand, has no pull request to link.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    record = HandoverRecord(receiver_login="receiver")
    renderer.plan.handover_record = record

    output = renderer.render().html

    assert f'<p class="meta-line">{record.label}</p>' in output


def test_a_deferred_plans_masthead_says_it_is_deferred():
    """
    A plan whose every item is deferred is set aside as a whole.
    """
    output = make_renderer([item("a", ItemStatus.DEFERRED)]).render().html
    assert f'<p class="meta-line">{Deferral().label}</p>' in output


def test_a_plan_worked_on_says_nothing_of_being_set_aside():
    """
    Its masthead names no reason the plan is set aside.
    """
    renderer = make_renderer([item("a", ItemStatus.NOT_STARTED)])
    output = renderer.render().html
    assert [
        f'<p class="meta-line">{set_aside.label}' in output
        for set_aside in [HandoverRecord(receiver_login="receiver"), Deferral()]
    ] == [False, False]


# %% sources on the item card


def page_carding(card_item: Item) -> str:
    """
    :param card_item: The one item of the plan.
    :return: The page of a plan showing that item as a card in its track.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[card_item],
    )
    return (
        PlanPage(
            site_assets=SampleSiteAssets.SAMPLE_SITE.value,
            plan=plan,
            roadmap_text="",
            live_pull_requests=LivePullRequests(),
        )
        .render()
        .html
    )


@pytest.mark.parametrize(
    ("status", "set_aside"),
    [(ItemStatus.DEFERRED, True), (ItemStatus.NOT_STARTED, False)],
)
def test_only_the_card_of_an_item_set_aside_carries_the_set_aside_class(
    status: ItemStatus, set_aside: bool
):
    """
    A deferred item's card is dimmed; a not-started one's is not.
    """
    output = page_carding(item("a", status))
    assert (
        f'class="item {Item.status_css_class(status=status)} {ItemCard.set_aside_css_class}"'
        in output
    ) is set_aside


def test_the_item_card_links_each_source_with_its_title_and_relevance():
    """
    The item card links each source with its title and relevance.
    """
    output = page_carding(item("a", ItemStatus.NOT_STARTED, sources=[ITEM_SOURCE]))

    assert (
        f'<a href="{ITEM_SOURCE.web_url}" target="_blank" rel="noopener">'
        f"{ITEM_SOURCE.title} ↗</a>"
        f'<span class="source-relevance">{ITEM_SOURCE.relevance}</span>'
    ) in output


def test_the_card_of_an_item_without_sources_has_no_sources_section():
    """
    The card of an item without sources has no sources section.
    """
    output = page_carding(item("a", ItemStatus.NOT_STARTED))

    assert 'class="sources"' not in output


# %% sidebar next-step links


def test_render_gives_each_item_card_a_stable_id_anchor():
    """
    Render gives each item card a stable id anchor.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.NOT_STARTED)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'id="item-a"' in output


def test_render_links_a_ready_to_start_sidebar_entry_to_its_item_card():
    """
    Render links a ready to start sidebar entry to its item card.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[
            item("a", ItemStatus.DONE),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
    )
    output = renderer.render().html
    assert 'href="#item-b"' in output
    assert 'data-item-identifier="b"' in output
    assert 'onclick="planPageHighlightItem(event, this)"' in output


def test_render_links_a_drift_sidebar_entry_to_its_item_card():
    """
    Render links a drift sidebar entry to its item card.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.DONE, pull_request_number=1)],
    )
    renderer = PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository
        ),
    )
    output = renderer.render().html
    assert 'href="#item-a"' in output
    assert 'data-item-identifier="a"' in output


# %% status counts


def test_status_counts_cover_every_status_even_when_zero():
    """
    Status counts cover every status even when zero.
    """
    renderer = make_renderer([item("a", ItemStatus.DONE)])
    summary = renderer.render().overview
    assert summary.status_counts[ItemStatus.DONE] == 1
    assert summary.status_counts[ItemStatus.BLOCKED] == 0


def test_items_that_landed_and_were_dropped_count_as_done():
    """
    Items that landed and were dropped count as done.
    """
    renderer = make_renderer([item("a", ItemStatus.DONE)])
    renderer.plan.landed_item_count = 2

    summary = renderer.render().overview

    assert summary.status_counts[ItemStatus.DONE] == 1 + renderer.plan.landed_item_count


# %% track order


def test_track_lists_each_item_after_the_same_track_item_it_depends_on():
    """
    Track lists each item after the same track item it depends on.
    """
    first = item("a", ItemStatus.NOT_STARTED)
    last = item("b", ItemStatus.NOT_STARTED, depends_on=["c"])
    middle = item("c", ItemStatus.NOT_STARTED, depends_on=["a"])
    track = Track(id="track-1", name="Track One", wave="wave-1")

    section = TrackSection.from_track(track=track, track_items=[last, first, middle])

    assert section.items == [first, middle, last]


def test_an_item_depending_only_on_another_plan_starts_its_own_chain():
    """
    An item depending only on another plan starts its own chain.
    """
    foreign_dependent = item(
        "a",
        ItemStatus.NOT_STARTED,
        depends_on=[foreign_reference(ForeignItemId.READY)],
    )
    track = Track(id="track-1", name="Track One", wave="wave-1")

    section = TrackSection.from_track(track=track, track_items=[foreign_dependent])

    assert section.items == [foreign_dependent]
