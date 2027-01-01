"""
Tests for plan_site/hub_page.py's cards: a plan's progress on its repository's index.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

from basstler.plan.model import Deferral, HandoverRecord, ItemStatus, ManifestKey
from basstler.plan_site.hub_page import (
    CountedItem,
    HubPage,
    PlanSummary,
    RepositoryIndexPage,
    RepositorySummary,
    SetAsidePlanAttribute,
    SiteSummary,
    StageShare,
)
from basstler.plan.structure import Plan, ProgressStage

from basstler.plan_site.recommendations import (
    RankingPanel,
    Recommendations,
    TaskEntryPoint,
)
from basstler.recommender.priority_policy import DefaultPriorityPolicy
from basstler.recommender.work_ranker import WorkRanker
from basstler_testing.manifest_builders import manifest_item, minimal_plan

from .plan_page_builders import SampleSiteAssets


def summary(
    done: int = 1, total: int = 4, started: int = 0, reviewed: int = 0
) -> PlanSummary:
    """
    Build one :class:`PlanSummary` for a test, counting items that reached each stage.

    :param done: How many items are done.
    :param total: How many items there are.
    :param started: How many items have begun.
    :param reviewed: How many items are past their author's review.
    """
    reached_counts = {
        ProgressStage.STARTED: started,
        ProgressStage.REVIEWED: reviewed,
        ProgressStage.DONE: done,
    }
    return PlanSummary(
        id="plan-a",
        title="Plan A",
        description="desc",
        counted_items=[
            CountedItem(
                status=ItemStatus.DONE if position < done else ItemStatus.IN_PROGRESS,
                reached_stages=[
                    stage for stage in ProgressStage if position < reached_counts[stage]
                ],
                listing_url=None,
                number=None,
            )
            for position in range(total)
        ],
    )


# %% PlanSummary


def test_is_complete_requires_at_least_one_item():
    """
    Is complete requires at least one item.
    """
    assert not summary(done=0, total=0).is_complete


def test_is_complete_when_done_equals_total():
    """
    Is complete when done equals total.
    """
    assert summary(done=4, total=4).is_complete


def test_the_share_of_an_empty_plan_is_zero():
    """
    The share of an empty plan is zero.
    """
    assert summary(done=0, total=0).percentage_of(count=0) == 0.0


def test_a_share_is_a_fraction_of_total():
    """
    A share is a fraction of total.
    """
    assert summary(total=4).percentage_of(count=1) == 25.0


def test_the_stage_shares_are_the_started_reviewed_and_done_shares_in_stage_order():
    """
    The stage shares are the started reviewed and done shares in stage order.
    """
    card = summary(started=3, reviewed=2, done=1, total=4)
    assert card.stage_shares == [
        StageShare(stage=ProgressStage.STARTED, percentage=card.percentage_of(count=3)),
        StageShare(
            stage=ProgressStage.REVIEWED, percentage=card.percentage_of(count=2)
        ),
        StageShare(stage=ProgressStage.DONE, percentage=card.percentage_of(count=1)),
    ]


def test_the_stage_shares_label_joins_the_started_and_reviewed_shares():
    """
    The stage shares label joins the started and reviewed shares.
    """
    card = summary(started=3, reviewed=2, done=1, total=4)
    started, reviewed, _ = card.stage_shares
    assert card.stage_shares_label == f"{started.label} · {reviewed.label}"


def test_an_empty_plan_has_no_stage_shares_label():
    """
    An empty plan has no stage shares label.
    """
    assert summary(done=0, total=0).stage_shares_label is None


def test_a_stage_share_label_is_a_whole_percentage_and_its_stage():
    """
    A stage share label is a whole percentage and its stage.
    """
    share = StageShare(stage=ProgressStage.STARTED, percentage=40.0)
    assert share.label == f"40% {ProgressStage.STARTED}"


def test_progress_label_for_empty_plan():
    """
    Progress label for empty plan.
    """
    assert summary(done=0, total=0).progress_label == "no items yet"


def test_progress_label_shows_done_over_total():
    """
    Progress label shows done over total.
    """
    assert summary(done=1, total=4).progress_label == "1 / 4 done"


def test_a_stage_share_width_is_formatted_to_one_decimal_place():
    """
    A stage share width is formatted to one decimal place.
    """
    share = StageShare(stage=ProgressStage.DONE, percentage=100 / 3)
    assert share.width == "33.3%"


def test_css_class_is_plain_for_an_incomplete_plan():
    """
    Css class is plain for an incomplete plan.
    """
    assert summary(done=1, total=4).css_class == "plan-card"


def test_css_class_marks_a_complete_plan():
    """
    Css class marks a complete plan.
    """
    assert summary(done=4, total=4).css_class == "plan-card complete"


# %% what a plan's card counts


def test_a_plan_s_card_counts_its_items_and_those_that_landed():
    """
    A plan s card counts its items and those that landed.
    """
    plan = Plan.from_mapping(data=minimal_plan(landed_item_count=2))

    card = PlanSummary(
        id=plan.id,
        title=plan.title,
        description=plan.description,
        counted_items=CountedItem.from_plan(plan=plan),
    )

    assert (card.done, card.total) == (
        plan.landed_item_count,
        len(plan.items) + plan.landed_item_count,
    )


def plan_with_a_deferred_item() -> Plan:
    """
    :return: A plan holding a not-started item ``a`` and a deferred item ``b``.
    """
    return Plan.from_mapping(
        data=minimal_plan(
            **{
                ManifestKey.ITEMS.key: [
                    manifest_item("a"),
                    manifest_item("b", status=ItemStatus.DEFERRED.value),
                ]
            }
        )
    )


def test_a_plan_worked_on_does_not_count_its_items_set_aside():
    """
    A deferred item is not done for now, so it is neither done nor still to do.
    """
    plan = plan_with_a_deferred_item()
    assert CountedItem.from_plan(plan=plan) == [
        CountedItem.from_item(item=item) for item in plan.items_worked_on
    ]


def test_a_plan_set_aside_as_a_whole_counts_every_item():
    """
    Its card, shown only on asking, still says how far it got.
    """
    plan = plan_with_a_deferred_item()
    plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert CountedItem.from_plan(plan=plan) == [
        CountedItem.from_item(item=item) for item in plan.items
    ]


# %% plans handed over to someone else


def repository_with_a_handed_over_plan() -> tuple[
    RepositorySummary, PlanSummary, PlanSummary
]:
    """
    :return: A repository holding one plan its owner keeps and one handed over, then
        those two plans.
    """
    kept = summary(done=1, total=4)
    handed_over = dataclasses.replace(
        summary(done=0, total=3),
        id="plan-b",
        title="Plan B",
        set_aside=HandoverRecord(receiver_login="receiver"),
    )
    repository = RepositorySummary.over_plans(
        name="owner/repo",
        index_url="https://example.org/owner/repo/",
        plans=[kept, handed_over],
        skipped_plans=[],
    )
    return repository, kept, handed_over


def test_a_repository_counts_only_the_items_of_the_plans_it_keeps():
    """
    The items of a plan set aside are not worked on for now.
    """
    repository, kept, _ = repository_with_a_handed_over_plan()
    assert (repository.plans_worked_on, repository.done, repository.total) == (
        [kept],
        kept.done,
        kept.total,
    )


def test_an_index_hides_a_handed_over_plan_behind_a_checkbox():
    """
    The plan's card is rendered hidden, and a checkbox shows it again.
    """
    repository, _, handed_over = repository_with_a_handed_over_plan()

    html = RepositoryIndexPage(
        repository=repository,
        hub_url="https://example.org/",
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
    ).render()

    hidden_card = html.split(f"<div {SetAsidePlanAttribute.PLAN} hidden>")[1]
    assert hidden_card.split("</div>")[0].count(handed_over.title) == 1
    assert f'type="checkbox" {SetAsidePlanAttribute.TOGGLE}' in html


def test_an_index_without_a_handed_over_plan_has_no_checkbox():
    """
    There is nothing to show, so nothing offers to.
    """
    repository = RepositorySummary.over_plans(
        name="owner/repo",
        index_url="https://example.org/owner/repo/",
        plans=[summary()],
        skipped_plans=[],
    )

    html = RepositoryIndexPage(
        repository=repository,
        hub_url="https://example.org/",
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
    ).render()

    assert SetAsidePlanAttribute.TOGGLE not in html


def test_a_deferred_plan_is_hidden_like_a_handed_over_one():
    """
    Both are set aside, so the index counts neither and hides both.
    """
    repository = RepositorySummary.over_plans(
        name="owner/repo",
        index_url="https://example.org/owner/repo/",
        plans=[summary(), dataclasses.replace(summary(), set_aside=Deferral())],
        skipped_plans=[],
    )
    assert (len(repository.plans_worked_on), len(repository.set_aside_plans)) == (1, 1)


# %% a repository the build left out


def test_the_card_of_a_repository_left_out_says_why_and_counts_nothing():
    """
    Its plans were not read, which is not the same as having none.
    """
    left_out = RepositorySummary.left_out(
        name="owner/repo", reason="cannot fetch its notes"
    )
    policy = DefaultPriorityPolicy.read_shipped()

    html = HubPage(
        site=SiteSummary.over_repositories(repositories=[left_out]),
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        ranking_panel=RankingPanel(
            recommendations=Recommendations.from_ranked_work(
                ranked_work=WorkRanker(policy=policy).rank(repositories=()),
                locate_entry_point=lambda task: TaskEntryPoint(page_url=""),
                policy=policy,
                built_at=datetime.now(tz=UTC),
            ),
            file_url="",
        ),
    ).render()

    card = html.split(f"<h2>{left_out.name}</h2>")[1].split('<div class="bar">')[0]
    without_plans = dataclasses.replace(left_out, left_out_reason=None)
    assert without_plans.progress_label not in card
    assert f'<p class="card-error">{left_out.left_out_reason}</p>' in card
