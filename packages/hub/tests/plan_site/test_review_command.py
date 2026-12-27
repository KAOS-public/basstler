"""
Tests for the Review button: the commands it copies, and which work offers it.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.plan_site.hub_page import SiteStylesheet
from basstler.plan_site.private_day.private_day_panel import PrivateDayAttribute
from basstler.plan_site.private_day.private_task import PrivateTask, PrivateTaskMaker
from basstler.plan_site.review_command import PullRequestReview, ReviewProgram
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.observations import ObservedWork, Observations
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_reference import WorkReferenceText
from basstler.text_file import TextFile
from basstler_testing.constants.paths import BrowserScript
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_REPOSITORY

from .plan_page_builders import a_renderer_carding_one_item
from .private_day_making import PrivateMorning
from .test_private_day import OPEN_PULL_REQUEST
from .test_private_hub import (
    LOW_TARGETS,
    PHONE_WIDTH,
    hub_page,
    open_hub,
    show_recommended,
)

WITH_PULL_REQUEST = "owner/repo:teaching/course-page"
"""
Work whose ranking names an open pull request.
"""

WITHOUT_PULL_REQUEST = "owner/repo#4"
"""
An issue nobody opened a pull request for.
"""

REVIEW = PullRequestReview(
    pull_request=PullRequestReference(
        repository=Repository(owner="o", name="r"), number=1
    )
)
"""
The review of one pull request.
"""


@pytest.fixture
def morning(tmp_path: Path) -> PrivateMorning:
    """
    The dataset's morning.
    """
    return PrivateMorning.in_folder(folder=tmp_path)


def assessed(morning: PrivateMorning, work_name: str) -> AssessedTask:
    """
    :param morning: A morning.
    :param work_name: A piece of its work.
    :return: What it knows of the work.
    """
    [task] = [
        task
        for task in morning.facts.tasks
        if WorkReferenceText().write(owned=task.work_reference) == work_name
    ]
    return task


def made(morning: PrivateMorning, task: AssessedTask) -> PrivateTask:
    """
    :param morning: A morning.
    :param task: What it knows of one piece of work.
    :return: The task as its page shows it.
    """
    return PrivateTaskMaker(facts=morning.facts).task_from(task=task)


# %% the commands


@pytest.mark.parametrize(
    ("program", "with_values", "with_agents", "command"),
    [
        (ReviewProgram.SESSION, True, True, "/review-page o/r#1 --values"),
        (ReviewProgram.SESSION, True, False, "/review-page o/r#1 --values --no-agents"),
        (ReviewProgram.SESSION, False, True, "/review-page o/r#1"),
        (ReviewProgram.SESSION, False, False, "/review-page o/r#1 --no-agents"),
        (ReviewProgram.TERMINAL, True, True, "review-page o/r#1 --serve --values"),
        (
            ReviewProgram.TERMINAL,
            True,
            False,
            "review-page o/r#1 --serve --values --no-agents",
        ),
        (ReviewProgram.TERMINAL, False, True, "review-page o/r#1 --serve"),
        (ReviewProgram.TERMINAL, False, False, "review-page o/r#1 --serve --no-agents"),
    ],
)
def test_the_command_says_what_was_chosen(
    program: ReviewProgram, with_values: bool, with_agents: bool, command: str
):
    """
    Values are asked for, agents are left out.
    """
    assert (
        REVIEW.command(
            program=program, with_values=with_values, with_agents=with_agents
        )
        == command
    )


# %% which work offers a review


def test_an_open_pull_request_gives_the_button(morning: PrivateMorning):
    """
    The one the ranking names.
    """
    task = made(morning, assessed(morning, WITH_PULL_REQUEST))

    assert task.review_pull_request == PullRequestReference(
        repository=Repository(owner="owner", name="repo"), number=41
    )


def test_work_without_a_pull_request_offers_no_review(morning: PrivateMorning):
    """
    An issue.
    """
    task = made(morning, assessed(morning, WITHOUT_PULL_REQUEST))

    assert task.review_pull_request is None


@pytest.mark.parametrize("was_merged", [True, False], ids=["merged", "closed"])
def test_a_pull_request_that_is_over_offers_no_review(
    morning: PrivateMorning, was_merged: bool
):
    """
    It was read as such.
    """
    reference = assessed(morning, WITH_PULL_REQUEST).work_reference
    over = replace(
        OPEN_PULL_REQUEST, state=RestPullRequestState.CLOSED, was_merged=was_merged
    )
    observations = Observations.read_from(folder=morning.private_folder)
    observed = ObservedWork(work=reference, pull_request=over)
    replace(observations, works=(*observations.works, observed)).write_to(
        folder=morning.private_folder
    )

    task = made(morning, assessed(morning, WITH_PULL_REQUEST))

    assert task.review_pull_request is None


def test_a_pull_request_of_another_repository_names_its_own(morning: PrivateMorning):
    """
    Not the one its plan is in.
    """
    elsewhere: SeenPullRequest = replace(
        OPEN_PULL_REQUEST, repository=Repository(owner="other", name="tool"), number=7
    )
    task = made(
        morning,
        replace(assessed(morning, WITH_PULL_REQUEST), open_pull_request=elsewhere),
    )

    assert task.review_pull_request == elsewhere.reference


def test_the_task_keeps_its_review_in_the_days_file(morning: PrivateMorning):
    """
    The day is read back as it was written.
    """
    task = made(morning, assessed(morning, WITH_PULL_REQUEST))

    assert PrivateTask.from_json(data=task.to_json()) == task


@pytest.mark.parametrize(
    ("state", "draft", "offered"),
    [
        (RestPullRequestState.OPEN, False, True),
        (RestPullRequestState.OPEN, True, True),
        (RestPullRequestState.CLOSED, False, False),
    ],
    ids=["ready", "draft", "closed"],
)
def test_a_plan_card_offers_a_review_of_an_open_pull_request(
    state: RestPullRequestState, draft: bool, offered: bool
):
    """
    Draft or not.
    """
    renderer = a_renderer_carding_one_item(PullRequestRecord(state=state, draft=draft))

    assert ('class="review-choices"' in renderer.render().html) is offered


# %% in a browser


def choices_of(shown: Locator) -> Locator:
    """
    :param shown: A task or card with a pull request.
    :return: Its unfolded choices.
    """
    button = shown.get_by_role("button", name=PullRequestReview.label, exact=True)
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_contain_text("\u25be")
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(button).to_contain_text("\u25b4")
    return shown.locator(".review-choices")


def copied_by(browser_page: Page, choices: Locator) -> list[str]:
    """
    :param browser_page: The page, recording what is copied.
    :param choices: Unfolded choices.
    :return: What each of its copy buttons copies.
    """
    browser_page.evaluate("window.copiedTexts.length = 0")
    for button in choices.get_by_role("button").all():
        button.click()
    return browser_page.evaluate("window.copiedTexts")


def expected(pull_request: str, *, values: bool, agents: bool) -> list[str]:
    """
    :param pull_request: A pull request as ``owner/name#number``.
    :param values: Whether values are asked for.
    :param agents: Whether agents are used.
    :return: The command for a session and for a terminal.
    """
    owner, name, number = pull_request.replace("#", "/").split("/")
    review = PullRequestReview(
        pull_request=PullRequestReference(
            repository=Repository(owner=owner, name=name), number=int(number)
        )
    )
    return [
        review.command(program=program, with_values=values, with_agents=agents)
        for program in ReviewProgram
    ]


def test_the_copied_commands_follow_the_boxes(
    browser_page: Page, morning: PrivateMorning
):
    """
    Both boxes are ticked at first, and pressing Review again folds them away.
    """
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    browser_page.reload()
    browser_page.set_viewport_size({"width": PHONE_WIDTH, "height": 900})
    open_hub(browser_page, morning.day)
    show_recommended(browser_page)
    shown = browser_page.locator(f'[{PrivateDayAttribute.WORK}="{WITH_PULL_REQUEST}"]')
    choices = choices_of(shown)
    values = choices.get_by_label("With values")
    agents = choices.get_by_label("With agents")

    assert values.is_checked()
    assert agents.is_checked()
    assert copied_by(browser_page, choices) == expected(
        "owner/repo#41", values=True, agents=True
    )
    values.uncheck()
    agents.uncheck()
    assert copied_by(browser_page, choices) == expected(
        "owner/repo#41", values=False, agents=False
    )
    assert browser_page.evaluate("document.documentElement.scrollWidth") == PHONE_WIDTH
    assert browser_page.evaluate(TextFile(path=LOW_TARGETS).read()) == []
    shown.get_by_role("button", name=PullRequestReview.label, exact=True).click()
    expect(choices).to_be_hidden()


def test_the_public_ranking_offers_a_review(browser_page: Page):
    """
    Where no day of the owner's is shown.
    """
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    browser_page.reload()
    browser_page.set_content(hub_page())
    browser_page.add_style_tag(content=SiteStylesheet().render())
    show_recommended(browser_page)
    shown = browser_page.locator(".hub-main .recommended-task").filter(
        has=browser_page.get_by_role("button", name=PullRequestReview.label)
    )

    assert copied_by(browser_page, choices_of(shown)) == expected(
        "owner/repo#41", values=True, agents=True
    )


def test_a_plan_card_copies_the_commands(browser_page: Page):
    """
    On a plan page.
    """
    renderer = a_renderer_carding_one_item(
        PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
    )
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    browser_page.reload()
    browser_page.set_content(renderer.render().html)

    assert copied_by(browser_page, choices_of(browser_page.locator(".item"))) == (
        expected(f"{PLAN_UNDER_TEST_REPOSITORY}#1", values=True, agents=True)
    )


@pytest.mark.parametrize(
    ("pull_request_state", "look"),
    [(OPEN_PULL_REQUEST, "action-button"), (None, "quiet-button")],
    ids=["it is the action", "beside another action"],
)
def test_the_button_looks_like_the_main_action_where_it_is_one(
    browser_page: Page,
    morning: PrivateMorning,
    pull_request_state: SeenPullRequest | None,
    look: str,
):
    """
    A review's only button, else a quiet one.
    """
    task = assessed(morning, WITH_PULL_REQUEST)
    shown_task = made(morning, replace(task, open_pull_request=pull_request_state))
    open_hub(browser_page, replace(morning.day, today=(shown_task,)))
    button = browser_page.locator(".today").get_by_role(
        "button", name=PullRequestReview.label, exact=True
    )

    expect(button).to_have_class(f"{look} review-toggle")
