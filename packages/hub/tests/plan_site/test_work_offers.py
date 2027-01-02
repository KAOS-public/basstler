"""
Tests for what a recommended task offers its owner, and the button the hub shows for it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from functools import partial
from pathlib import Path

import pytest

from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.states import RestPullRequestState
from basstler.locations import PathEnumeration
from basstler.plan_site.cards import (
    ItemCard,
    PlanItemKickoffInvocation,
    PromotionButton,
    StartNowAction,
)
from basstler.plan_site.exceptions import CardWithoutOffer
from basstler.plan_site.hub_page import HubPage, SiteSummary
from basstler.recommender.offers import (
    CommandOffer,
    ContributeOffer,
    HeldBackOffer,
    OfferLabel,
    OpenPageOffer,
    WorkOffer,
)
from basstler.plan_site.recommendations import (
    DayQueue,
    RankingPanel,
    Recommendations,
    RecommendedTask,
    TaskEntryPoint,
)
from basstler.recommender.work_ranker import DayQueueBasis
from basstler.recommender.work_task import (
    PlanItemTask,
    PullRequestStageTask,
    ReadyToPromote,
    StartableItemTask,
    WaitingReason,
    WaitingWork,
)
from basstler.stack.promotability import PromotionBlocker
from basstler.text_file import TextFile
from basstler_testing.constants.site import SiteRepository

from .plan_page_builders import SampleSiteAssets, a_renderer_carding_one_item

# %% addresses under test


class OfferedAddress(StrEnum):
    """
    An address an offer under test opens.
    """

    FORM = "https://github.com/upstream/project/compare/main...a"
    """
    An upstream's pull request form.
    """

    PAGE = "https://github.com/owner/project/issues/1"
    """
    The page of an issue.
    """


# %% the button the hub shows


class TaskButton(PathEnumeration):
    """
    The markup of the button the hub shows for a task, by what the task offers.
    """

    COMMAND = Path(__file__).parent / "task_buttons" / "command.html"
    """
    Copies the command that resolves the task's plan item.
    """

    CONTRIBUTE = Path(__file__).parent / "task_buttons" / "contribute.html"
    """
    Opens the upstream's prefilled pull request form.
    """

    HELD_BACK = Path(__file__).parent / "task_buttons" / "held_back.html"
    """
    Says to finish other work first.
    """

    OPEN_PAGE = Path(__file__).parent / "task_buttons" / "open_page.html"
    """
    Opens the task's page.
    """

    @property
    def markup(self) -> str:
        """
        The button's markup.
        """
        return TextFile(path=self.value).read().rstrip()


@pytest.fixture
def contribution(plan_item: RecommendedTask) -> RecommendedTask:
    """
    A task whose pull request can be opened on the upstream.
    """
    return dataclasses.replace(
        plan_item,
        action_label=OfferLabel.CONTRIBUTE,
        command=None,
        contribution_url="https://github.com/upstream/project/compare/main...a?title=a&body=b",
    )


def ranking_of(task: RecommendedTask) -> Recommendations:
    """
    :param task: A published task.
    :return: The ranking holding that task alone, while one pull request waits for
        review and one may.
    """
    return Recommendations(
        built_at=datetime(2030, 1, 1, tzinfo=UTC),
        tasks=(task,),
        day_queues=(
            DayQueue(basis=DayQueueBasis.DIVERSE, label="Diverse", tasks=(task,)),
        ),
        maximum_point_budget_for_the_day=8,
        slots_without_source=(),
        waiting=(
            WaitingWork(
                repository=task.repository,
                title="waiting",
                page_url=task.page_url,
                reason=WaitingReason.REVIEW,
            ),
        ),
        awaiting_review_limit=1,
    )


def over_the_limit(ranking: Recommendations) -> Recommendations:
    """
    :param ranking: A ranking.
    :return: The ranking under a policy letting no pull request wait for review.
    """
    return dataclasses.replace(ranking, awaiting_review_limit=0)


def button_shown(ranking: Recommendations) -> str:
    """
    :param ranking: A ranking of one task.
    :return: The markup of the task's button on the hub.
    """
    page = HubPage(
        site=SiteSummary.over_repositories(repositories=[]),
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        ranking_panel=RankingPanel(recommendations=ranking, file_url=""),
    ).render()
    [_, actions, *_] = page.split('<div class="task-actions">')
    return actions.split("<details")[0].strip()


def test_a_task_of_a_plan_item_shows_the_button_copying_its_command(
    plan_item: RecommendedTask,
):
    """
    The button's text is the one of the item's card.
    """
    assert button_shown(ranking_of(plan_item)) == TaskButton.COMMAND.markup


def test_a_task_opening_a_pull_request_upstream_shows_the_link_to_its_form(
    contribution: RecommendedTask,
):
    """
    The link opens in a new tab, as on the item's card.
    """
    assert button_shown(ranking_of(contribution)) == TaskButton.CONTRIBUTE.markup


def test_a_task_offering_neither_shows_the_link_to_its_page(issue: RecommendedTask):
    """
    No plan item holds the issue, so only its page takes it up.
    """
    assert button_shown(ranking_of(issue)) == TaskButton.OPEN_PAGE.markup


def test_new_work_over_the_limit_shows_a_button_that_does_nothing(
    issue: RecommendedTask,
):
    """
    Its hover title says why.
    """
    assert (
        button_shown(over_the_limit(ranking_of(issue))) == TaskButton.HELD_BACK.markup
    )


# %% what a task offers


def test_a_task_offers_the_command_of_its_plan_item(plan_item: RecommendedTask):
    """
    Under the label the item's card gives it.
    """
    assert plan_item.offer == CommandOffer(
        label=plan_item.action_label, command=plan_item.command
    )


def test_a_task_with_a_form_offers_it_before_its_command(
    contribution: RecommendedTask, plan_item: RecommendedTask
):
    """
    A task that carries both is taken up on the upstream.
    """
    task = dataclasses.replace(contribution, command=plan_item.command)

    assert task.offer == ContributeOffer(form_url=str(contribution.contribution_url))


def test_a_task_with_neither_offers_its_page(issue: RecommendedTask):
    """
    Nothing but its page takes the issue up.
    """
    assert issue.offer == OpenPageOffer(page_url=issue.page_url)


def test_new_work_is_held_back_once_the_limit_is_passed(issue: RecommendedTask):
    """
    At the limit it is still offered.
    """
    ranking = ranking_of(issue)
    assert ranking.offer_of(task=issue) == issue.offer

    passed = over_the_limit(ranking)

    assert passed.offer_of(task=issue) == HeldBackOffer(reason=passed.over_limit_reason)


def test_work_underway_is_offered_past_the_limit(plan_item: RecommendedTask):
    """
    Only new work adds to what waits for review.
    """
    underway = dataclasses.replace(plan_item, starts_new_work=False)
    passed = over_the_limit(ranking_of(underway))
    assert passed.is_over_awaiting_review_limit

    assert passed.offer_of(task=underway) == underway.offer


def test_a_command_without_a_label_is_offered_under_its_own_text(
    plan_item: RecommendedTask,
):
    """
    The button then says what it runs.
    """
    task = dataclasses.replace(plan_item, action_label=None)

    assert task.offer == CommandOffer(
        label=plan_item.command, command=plan_item.command
    )


def test_a_published_task_that_names_no_kind_has_none(plan_item: RecommendedTask):
    """
    A ranking is read though one of its tasks leaves the kind out.
    """
    published = plan_item.to_json()
    del published["kind"]

    assert RecommendedTask.from_json(data=published) == dataclasses.replace(
        plan_item, kind=None
    )


# %% a card that offers nothing


@pytest.mark.parametrize(
    "make_task",
    [
        StartableItemTask,
        partial(PullRequestStageTask, stage=ReadyToPromote),
    ],
    ids=["starting an item", "opening a pull request upstream"],
)
def test_a_ranked_task_whose_card_offers_nothing_is_refused(
    make_task: Callable[..., PlanItemTask],
):
    """
    The card is the only place the task is taken up, so the ranking and the page
    disagree.
    """
    page = a_renderer_carding_one_item(
        PullRequestRecord(state=RestPullRequestState.OPEN)
    )
    [item] = page.plan.items
    task = make_task(repository=SiteRepository.PROJECT.value, plan=page.plan, item=item)

    with pytest.raises(CardWithoutOffer) as refused:
        TaskEntryPoint.on_item_card(
            task=task,
            card=ItemCard(item=item, dependency_chips=[], action=None),
            card_url=OfferedAddress.PAGE,
        )

    assert refused.value.card_url == OfferedAddress.PAGE


# %% an offer without a button


@pytest.mark.parametrize(
    ("offer", "instruction"),
    [
        (CommandOffer(label="Resume", command="/resume-it"), "/resume-it"),
        (ContributeOffer(form_url=OfferedAddress.FORM), OfferedAddress.FORM),
        (OpenPageOffer(page_url=OfferedAddress.PAGE), OfferedAddress.PAGE),
        (
            HeldBackOffer(reason="two wait"),
            f"{OfferLabel.FINISH_OR_PARK}: two wait",
        ),
        (
            StartNowAction(plan_id="a-plan", item_identifier="an-item"),
            PlanItemKickoffInvocation(
                plan_id="a-plan", item_identifier="an-item"
            ).command_line,
        ),
        (
            PromotionButton(
                upstream_repository=SiteRepository.PROJECT.value,
                form_url=OfferedAddress.FORM,
                blockers=(PromotionBlocker.DRAFT, PromotionBlocker.CHECKS_FAILED),
            ),
            f"{OfferLabel.CONTRIBUTE}: {PromotionBlocker.DRAFT.value}; "
            f"{PromotionBlocker.CHECKS_FAILED.value}",
        ),
    ],
)
def test_an_offer_says_in_words_what_its_button_does(
    offer: WorkOffer, instruction: str
):
    """
    The command, the address, or what the work waits for.
    """
    assert offer.instruction == instruction


def test_an_offer_of_no_kind_cannot_be_made():
    """
    It would promise a command, an address or a reason and have none.
    """
    with pytest.raises(TypeError):
        WorkOffer(label=OfferLabel.OPEN)
