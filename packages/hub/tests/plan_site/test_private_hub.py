"""
Tests for the owner's own day on the hub page: how little of it a reader has to read,
that each button does something, and that a hub without the day is the page it was.
"""

from __future__ import annotations

from dataclasses import replace
from html import unescape
from pathlib import Path

import jinja2
import pytest
from playwright.sync_api import Locator, Page

from basstler import render_common
from basstler.plan_site.hub_page import (
    HubPage,
    RepositorySummary,
    SiteStylesheet,
    SiteSummary,
)
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.private_day.private_day import PrivateDay, PrivateDayMaker
from basstler.plan_site.private_day.private_day_panel import (
    PrivateDayAttribute,
    PrivateDayPanel,
)
from basstler.plan_site.private_day.task_actions import (
    ActionLabel,
    QuietLabel,
    TextToPaste,
)
from basstler.plan_site.recommendations import (
    HubTab,
    RankingPanel,
    RankingPanelAttribute,
    Recommendations,
)
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.text_file import TextFile

from basstler_testing.constants.paths import (
    BrowserScript,
    DailyListDataset,
)

from .private_day_making import PrivateMorning

MOST_WORDS_TODAY = 150
"""
How many words Today may show with five tasks.
"""

MOST_WORDS_WHY_THESE = 90
"""
How many words may say why the day is as it is.
"""

LOW_TARGETS = Path(__file__).with_name("low_targets.js")
"""
Lists what can be pressed and is lower than a finger needs.
"""

PHONE_WIDTH = 390
"""
How wide a phone is.
"""

LISTED_TASK = ".recommended-task"
"""
What finds each task the page shows.
"""


@pytest.fixture
def day(tmp_path: Path) -> PrivateDay:
    """
    An invented person's day, where nothing keeps their answers yet.
    """
    return PrivateMorning.in_folder(folder=tmp_path).day


@pytest.fixture
def answered_day(tmp_path: Path) -> PrivateDay:
    """
    The same day where something keeps the answers.
    """
    morning = PrivateMorning.in_folder(folder=tmp_path / "answered")
    return PrivateDayMaker(
        facts=morning.facts,
        benefit_order=morning.settings.order_catalogue().benefit_order,
        short_texts=morning.short_texts,
        are_answers_kept=True,
    ).private_day


def hub_page(day: PrivateDay | None = None) -> str:
    """
    :param day: The owner's own day, ``None`` for the page every reader sees.
    :return: A hub of one repository, ranking the dataset's work.
    """
    left_out = RepositorySummary.left_out(name="owner/repo", reason="no notes yet")
    return HubPage(
        site=SiteSummary.over_repositories(repositories=[left_out]),
        stylesheet_url="site.css",
        ranking_panel=RankingPanel(
            recommendations=Recommendations.read_from(
                file=DailyListDataset.RECOMMENDATIONS.value
            ),
            file_url="recommendations.json",
        ),
        private_day_panel=None if day is None else PrivateDayPanel(private_day=day),
    ).render()


def open_hub(page: Page, day: PrivateDay) -> None:
    """
    :param page: A browser page.
    :param day: The day the hub opened in it shows.
    """
    page.set_content(hub_page(day))
    page.add_style_tag(content=SiteStylesheet().render())


def words_a_reader_sees(shown: Locator) -> list[str]:
    """
    :param shown: A part of a page.
    :return: Its words, a sign or a separator alone being none.
    """
    return [
        word
        for word in shown.inner_text().split()
        if any(character.isalnum() for character in word)
    ]


def show_recommended(page: Page) -> None:
    """
    :param page: A browser page showing the hub, whose Recommended tab it opens.
    """
    tab = HubTab.RECOMMENDED
    page.locator(f'[{RankingPanelAttribute.TAB}="{tab}"]').click()
    page.locator(f'[{RankingPanelAttribute.TAB_PANEL}="{tab}"]').wait_for()


def names_of(tasks: Locator) -> list[str]:
    """
    :param tasks: Tasks of a page.
    :return: The work of each.
    """
    return [task.get_attribute(PrivateDayAttribute.WORK) for task in tasks.all()]


def answers_offered_by(task: Locator) -> list[str]:
    """
    :param task: A task of a page.
    :return: What its buttons that answer something read.
    """
    return task.locator(f"[{PrivateDayAttribute.ANSWER}]").all_inner_texts()


# %% without a day


def test_a_hub_without_a_private_day_has_no_part_of_one(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    It is the same page when the templates of the day are empty, and shows the ranking.
    """
    page = hub_page()
    published = Recommendations.read_from(file=DailyListDataset.RECOMMENDATIONS.value)
    environment = render_common.create_template_environment()
    emptied = dict.fromkeys(
        (
            SiteTemplate.PRIVATE_DAY_PARTS.name,
            SiteTemplate.PRIVATE_DAY_SCRIPT.name,
            SiteTemplate.PRIVATE_ANSWERS_SCRIPT.name,
        ),
        "",
    )
    environment.loader = jinja2.ChoiceLoader(
        [jinja2.DictLoader(emptied), environment.loader]
    )
    monkeypatch.setattr(
        render_common, "create_template_environment", lambda: environment
    )

    assert hub_page() == page
    assert not [
        attribute for attribute in PrivateDayAttribute if f"{attribute}=" in page
    ]
    titles = {task.title for task in published.tasks}
    assert titles
    assert not [title for title in titles if title not in unescape(page)]


# %% with one


def test_today_and_recommended_show_the_days_tasks(browser_page: Page, day: PrivateDay):
    """
    And none of the ranking's.
    """
    open_hub(browser_page, day)
    [today] = browser_page.locator(".today").all()
    others = browser_page.locator(f".hub-main {LISTED_TASK}")

    assert names_of(today.locator(LISTED_TASK)) == [
        task.written_name for task in day.today
    ]
    assert names_of(others) == [
        task.written_name for area in day.other_tasks for task in area.tasks
    ]


def test_no_task_shows_more_words_than_its_limit(
    browser_page: Page, answered_day: PrivateDay
):
    """
    With every button there can be, and Today with five tasks.
    """
    [first, *_] = answered_day.today
    five = replace(answered_day, today=(*answered_day.today, first))
    open_hub(browser_page, five)
    show_recommended(browser_page)
    tasks = browser_page.locator(LISTED_TASK).all()
    [today] = browser_page.locator(".today").all()

    assert len(tasks) == len(five.today) + five.other_task_count
    for task in tasks:
        assert 0 < len(words_a_reader_sees(task)) <= FoldedTaskLimits().most_words
    assert len(five.today) == 5
    assert len(words_a_reader_sees(today)) <= MOST_WORDS_TODAY


def test_a_press_copies_the_text_and_says_where_it_goes(
    browser_page: Page, day: PrivateDay
):
    """
    The issue goes into a plan of its repository.
    """
    [calendar] = [
        task
        for area in day.other_tasks
        for task in area.tasks
        if isinstance(task.action, TextToPaste)
        and task.action.repository is not None
        and task.action.label == ActionLabel.PLAN
    ]
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    browser_page.reload()
    open_hub(browser_page, day)
    show_recommended(browser_page)
    shown = browser_page.locator(
        f'[{PrivateDayAttribute.WORK}="{calendar.written_name}"]'
    )
    assert calendar.action.pasting_hint not in shown.inner_text()
    shown.get_by_role("button", name=ActionLabel.PLAN).click()

    assert shown.get_by_role("button", name="Copied!").is_visible()
    assert browser_page.evaluate("window.copiedTexts") == [calendar.action.copied_text]
    assert calendar.action.pasting_hint in shown.inner_text()


def test_every_task_has_an_action_and_no_button_that_does_nothing(day: PrivateDay):
    """
    Nothing keeps an answer yet, so none is asked for.
    """
    page = hub_page(day)
    assert PrivateDayAttribute.ANSWER not in page
    assert page.count('<div class="task-actions">') == (
        len(day.today) + day.other_task_count
    )


def test_a_task_can_be_put_off_or_done_where_the_answer_is_kept(
    browser_page: Page, answered_day: PrivateDay
):
    """
    A question can only be answered or put off, and done is there where nothing else can
    show it: a decision and a reading of no plan.
    """
    open_hub(browser_page, answered_day)
    [*others, asked] = browser_page.locator(f".today {LISTED_TASK}").all()

    assert answers_offered_by(asked) == [
        ActionLabel.KEEP,
        ActionLabel.DROP,
        QuietLabel.LATER,
    ]
    work_name = PrivateDayAttribute.WORK
    assert {
        task.get_attribute(work_name)
        for task in others
        if answers_offered_by(task) == list(QuietLabel)
    } == {"extra:choose-experiments", "extra:read-survey"}
    assert all(
        answers_offered_by(task) in ([QuietLabel.LATER], list(QuietLabel))
        for task in others
    )


def test_a_long_area_shows_its_first_tasks_until_asked(
    browser_page: Page, day: PrivateDay
):
    """
    The numbers of the others go on.
    """
    [area, *_] = day.other_tasks
    long_area = replace(area, tasks=area.tasks * 12)
    open_hub(browser_page, replace(day, other_tasks=(long_area,)))
    show_recommended(browser_page)
    shown = browser_page.locator(f".hub-main {LISTED_TASK} >> visible=true")

    assert shown.count() == PrivateDayPanel(private_day=day).first_task_count
    browser_page.get_by_text("Show all 12").click()
    assert shown.count() == 12


def test_work_nobody_judged_is_a_count_until_it_is_opened(
    browser_page: Page, day: PrivateDay
):
    """
    The timetable.
    """
    open_hub(browser_page, day)
    show_recommended(browser_page)
    [unjudged] = day.unjudged
    title = browser_page.get_by_role("link", name=unjudged.title)

    assert not title.is_visible()
    browser_page.get_by_text("1 more: nobody knows whom they help").click()
    assert title.is_visible()


@pytest.mark.parametrize("width", [PHONE_WIDTH, 1280])
def test_the_page_fits_its_width(
    browser_page: Page, answered_day: PrivateDay, width: int
):
    """
    On a phone and on a computer, with every button there can be.
    """
    browser_page.set_viewport_size({"width": width, "height": 900})
    open_hub(browser_page, answered_day)
    show_recommended(browser_page)
    assert browser_page.evaluate(
        TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read()
    )


def test_a_finger_can_press_everything_on_a_phone(
    browser_page: Page, answered_day: PrivateDay
):
    """
    Every link and button is at least forty points high.
    """
    browser_page.set_viewport_size({"width": PHONE_WIDTH, "height": 900})
    open_hub(browser_page, answered_day)
    show_recommended(browser_page)
    assert browser_page.evaluate(TextFile(path=LOW_TARGETS).read()) == []


# %% why these


def test_the_points_name_what_was_done_on_the_day(
    browser_page: Page, answered_day: PrivateDay
):
    """
    Only where something was.
    """
    line = browser_page.locator(".today .meta-line")
    open_hub(browser_page, answered_day)
    assert line.inner_text() == "3 / 6 points"

    open_hub(browser_page, replace(answered_day, done_points=2.0))

    assert line.inner_text() == "2 done and 3 listed of 6 points"


def test_why_these_opens_below_the_day_and_fits_a_phone(
    browser_page: Page, answered_day: PrivateDay
):
    """
    Folded at first; opened, it has at most ninety words.
    """
    browser_page.set_viewport_size({"width": PHONE_WIDTH, "height": 800})
    open_hub(browser_page, answered_day)
    fold = browser_page.locator(".why-these")
    assert not fold.get_by_role("listitem").first.is_visible()

    fold.locator("summary").click()

    reasons = answered_day.list_reasons
    assert fold.locator("li, .area-reasons > p").all_inner_texts() == [
        f"{line.subject} {line.text}"
        for line in (*reasons.areas, *reasons.listed, *reasons.left_out)
    ]
    assert len(words_a_reader_sees(fold)) == reasons.word_count <= MOST_WORDS_WHY_THESE
    assert browser_page.evaluate(TextFile(path=LOW_TARGETS).read()) == []
    assert browser_page.evaluate("document.documentElement.scrollWidth") == PHONE_WIDTH


def test_the_question_about_a_goal_is_as_large_as_a_task(
    browser_page: Page, answered_day: PrivateDay
):
    """
    Its heading leads no more than a task's title does.
    """
    open_hub(browser_page, answered_day)
    [task_size, question_size] = [
        browser_page.locator(heading).first.evaluate(
            "shown => getComputedStyle(shown).fontSize"
        )
        for heading in (f"{LISTED_TASK} h3", ".goal-question h3")
    ]

    assert question_size == task_size


def test_the_other_tasks_of_the_day_are_numbered_on(
    browser_page: Page, answered_day: PrivateDay
):
    """
    So that the reasons can name a task by its place.
    """
    open_hub(browser_page, answered_day)

    assert browser_page.locator(".today ol").get_attribute("start") == "2"
