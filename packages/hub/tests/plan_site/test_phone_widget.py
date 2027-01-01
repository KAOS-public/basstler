"""
Tests for the small file a phone's widget reads: which tasks of the ranking it holds,
how short their texts are, and where each of them opens.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest

from basstler.github.repository import GitHubAddress
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.phone_widget import (
    PhoneWidgetComposer,
    TextLimit,
    WidgetAction,
    WidgetTask,
)
from basstler.plan_site.recommendations import (
    DayQueue,
    HubTab,
    Recommendations,
    RecommendedTask,
)
from basstler.recommender.work_ranker import DayQueueBasis
from basstler.recommender.work_task import (
    IssueTask,
    OwnerStep,
    WaitingReason,
    WaitingWork,
)

from basstler_testing.constants.site import SiteRepository, SiteSampleText

# %% the ranking


@pytest.fixture
def composer() -> PhoneWidgetComposer:
    """
    Composes the file of the site under test.
    """
    return PhoneWidgetComposer(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL.value)
    )


@pytest.fixture
def issue() -> RecommendedTask:
    """
    A task with neither a page on the site nor a command.
    """
    return RecommendedTask(
        repository=SiteRepository.PROJECT.value,
        title="An issue",
        page_url=SiteRepository.PROJECT.value.issue_url(number=735),
        rank=1,
        task_source_name=IssueTask.source_name,
        kind=None,
        actionable_because="issue #735, opened by someone, is assigned to nobody",
        owner_step=OwnerStep.TAKE_ISSUE,
        starts_new_work=True,
        was_reviewed=False,
        leverage=0,
        freed_item_count=0,
        size_bucket=None,
        points=0,
        pull_request_url=None,
        action_label=None,
        command=None,
        findings=(),
    )


@pytest.fixture
def plan_item(composer: PhoneWidgetComposer, issue: RecommendedTask) -> RecommendedTask:
    """
    A task whose plan item has a card on the site, and whose pull request is ready to
    merge.
    """
    return dataclasses.replace(
        issue,
        title="A plan item",
        page_url=composer.address.item_url(
            repository=SiteRepository.NOTES.value,
            plan_identifier="a-plan",
            item_identifier="an-item",
        ),
        actionable_because="pull request #491 needs you to merge it",
        owner_step=OwnerStep.MERGE,
        action_label="Resume",
        command="/plan-item-resolve a-plan an-item",
    )


def ranking(*tasks: RecommendedTask) -> Recommendations:
    """
    :param tasks: The ranked tasks.
    :return: The ranking, whose diverse day holds every task and whose other day holds
        them in reverse.
    """
    return ranking_with_day(tasks=tasks, diverse_day=tasks)


def ranking_with_day(
    *, tasks: tuple[RecommendedTask, ...], diverse_day: tuple[RecommendedTask, ...]
) -> Recommendations:
    """
    :param tasks: The ranked tasks.
    :param diverse_day: The diverse day's tasks.
    :return: The ranking, whose other day holds the tasks in reverse.
    """
    return Recommendations(
        built_at=datetime(2030, 1, 1, tzinfo=UTC),
        tasks=tasks,
        day_queues=(
            DayQueue(basis=DayQueueBasis.KIND, label="bug", tasks=tasks[::-1]),
            DayQueue(
                basis=DayQueueBasis.DIVERSE,
                label="Diverse",
                tasks=diverse_day,
            ),
        ),
        maximum_point_budget_for_the_day=8,
        slots_without_source=(),
        waiting=(),
        awaiting_review_limit=3,
    )


def only_task(composer: PhoneWidgetComposer, task: RecommendedTask) -> WidgetTask:
    """
    :param composer: Composes the file.
    :param task: The one task of a ranking.
    :return: The task as the file holds it.
    """
    [shown] = composer.compose(recommendations=ranking(task)).tasks
    return shown


# %% which tasks


def test_the_tasks_are_the_diverse_days_in_its_order(
    composer: PhoneWidgetComposer, plan_item: RecommendedTask
):
    """
    The day's order is neither the ranking's nor the other day's.
    """
    one, two, three = [
        dataclasses.replace(plan_item, title=title) for title in ("one", "two", "three")
    ]
    recommendations = ranking_with_day(
        tasks=(one, two, three), diverse_day=(two, one, three)
    )

    widget = composer.compose(recommendations=recommendations)

    assert [task.title for task in widget.tasks] == [
        task.title for task in recommendations.diverse_day.tasks
    ]


def test_only_the_first_tasks_of_the_day_are_held(
    composer: PhoneWidgetComposer, plan_item: RecommendedTask
):
    """
    The day holds one task more than the file may.
    """
    tasks = [
        dataclasses.replace(plan_item, title=str(position))
        for position in range(composer.maximum_task_count + 1)
    ]

    widget = composer.compose(recommendations=ranking(*tasks))

    assert [task.title for task in widget.tasks] == [task.title for task in tasks[:-1]]


# %% short texts


@pytest.mark.parametrize(
    ("text", "shortened"),
    [
        pytest.param("Bug: short", "Bug: short", id="as long as allowed"),
        pytest.param("Bug: shorts", "Bug:…", id="one character too long"),
        pytest.param("Close the import", "Close the…", id="word ending at the limit"),
        pytest.param("incomprehensible", "incompreh…", id="one long word"),
        pytest.param("🌱" * 11, "🌱" * 9 + "…", id="long run of emoji"),
        pytest.param("Cut \ud83d", "Cut", id="half an emoji"),
        pytest.param("two\nlines", "two lines", id="line break"),
    ],
)
def test_a_text_is_cut_at_a_words_end(text: str, shortened: str):
    """
    Ten characters are allowed, the ellipsis included.
    """
    assert TextLimit(maximum_length=10).shorten(text=text) == shortened


def test_a_tasks_title_and_repository_name_are_shortened(
    composer: PhoneWidgetComposer, plan_item: RecommendedTask
):
    """
    The repository is named without its owner.
    """
    repository = dataclasses.replace(
        plan_item.repository, name="a_workshop_for_kites_lanterns_and_umbrellas"
    )
    title = (
        "Prove a file mechanical when recomputing a fix reproduces the head, "
        "and say so beside each file it proves"
    )

    shown = only_task(
        composer, dataclasses.replace(plan_item, title=title, repository=repository)
    )

    assert (shown.title, shown.place) == (
        "Prove a file mechanical when recomputing a fix reproduces the head, "
        "and say so beside each file it…",
        "a_workshop_for_kites_lanterns_and_umbre…",
    )


# %% where a task opens


def test_a_plan_items_task_opens_its_card(
    composer: PhoneWidgetComposer, plan_item: RecommendedTask
):
    """
    The button is labelled as the card labels its action.
    """
    assert only_task(composer, plan_item).actions == (
        WidgetAction(label=plan_item.action_label, url=plan_item.page_url),
    )


def test_a_task_without_a_page_on_the_site_opens_the_hubs_recommended_tab(
    composer: PhoneWidgetComposer, issue: RecommendedTask
):
    """
    An issue's own page is on GitHub, which the widget may not link.
    """
    assert only_task(composer, issue).actions == (
        WidgetAction(
            label=composer.label_without_action,
            url=composer.address.hub_tab_url(tab=HubTab.RECOMMENDED),
        ),
    )


def test_no_button_opens_github(
    composer: PhoneWidgetComposer, issue: RecommendedTask, plan_item: RecommendedTask
):
    """
    The issue's own page is on GitHub, and it is the first thing ready to merge.
    """
    github = urlsplit(GitHubAddress.WEB).netloc
    ready_issue = dataclasses.replace(issue, owner_step=OwnerStep.MERGE)
    assert urlsplit(ready_issue.page_url).netloc == github

    widget = composer.compose(recommendations=ranking(ready_issue, plan_item))

    actions = [action for task in widget.tasks for action in task.actions]
    addresses = [*actions, *widget.insight.actions, widget.see_all, widget.home]
    assert {urlsplit(link.url).netloc for link in addresses} == {
        urlsplit(composer.address.hub_url).netloc
    }


# %% what is said beside the tasks


def test_the_waiting_work_is_counted(
    composer: PhoneWidgetComposer, issue: RecommendedTask
):
    """
    Two pieces of work wait.
    """
    waiting = WaitingWork(
        repository=issue.repository,
        title="waiting",
        page_url=issue.page_url,
        reason=WaitingReason.REVIEW,
    )
    recommendations = dataclasses.replace(ranking(), waiting=(waiting, waiting))

    widget = composer.compose(recommendations=recommendations)

    assert widget.waiting_work_count == len(recommendations.waiting)


def test_the_insight_counts_what_is_ready_to_merge_beyond_the_day(
    composer: PhoneWidgetComposer, issue: RecommendedTask, plan_item: RecommendedTask
):
    """
    The day holds none of the two ready tasks; the first ranked of them is the tip.
    """
    second = dataclasses.replace(plan_item, title="ranked later")
    recommendations = ranking_with_day(
        tasks=(issue, plan_item, second), diverse_day=(issue,)
    )

    insight = composer.compose(recommendations=recommendations).insight

    assert insight.to_json() == {
        "big": "2",
        "text": "ready to merge",
        "tip": plan_item.title,
        "actions": [{"label": plan_item.action_label, "url": plan_item.page_url}],
    }


# %% the written file


def test_the_file_has_the_shape_the_widget_reads(
    composer: PhoneWidgetComposer, issue: RecommendedTask
):
    """
    Without a task ready to merge there is no insight.
    """
    recommendations = ranking(issue)
    recommended_tab = f"{SiteSampleText.SITE_URL}#recommended"

    written = composer.compose(recommendations=recommendations).to_json()

    assert written == {
        "at": recommendations.to_json()["built_at"],
        "tasks": [
            {
                "title": issue.title,
                "place": issue.repository.name,
                "time": issue.owner_step.value,
                "actions": [{"label": "Open", "url": recommended_tab}],
            }
        ],
        "waiting": 0,
        "more": {"label": "See all", "url": recommended_tab},
        "home": {"url": recommended_tab},
    }


def test_the_file_of_a_site_with_hundreds_of_tasks_stays_small(
    composer: PhoneWidgetComposer, plan_item: RecommendedTask
):
    """
    A widget reads at most 512 KB; the file stays far below, however long the ranking.
    """
    task = dataclasses.replace(plan_item, title="a long title " * 40)
    widget = composer.compose(recommendations=ranking(*[task] * 500))

    assert len(json.dumps(widget.to_json(), indent=2).encode()) < 8 * 1024
