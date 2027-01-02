"""
Tests for what a recommended task offers its owner, and the button the hub shows for it.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basstler.locations import PathEnumeration
from basstler.plan_site.hub_page import HubPage, SiteSummary
from basstler.plan_site.recommendations import (
    DayQueue,
    RankingPanel,
    Recommendations,
    RecommendedTask,
)
from basstler.recommender.work_ranker import DayQueueBasis
from basstler.recommender.work_task import WaitingReason, WaitingWork
from basstler.text_file import TextFile

from .plan_page_builders import SampleSiteAssets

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
        action_label="Contribute",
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
