"""
Tests for the served hub page filling the place of an answered task: without a reload,
with Undo, and with the last press winning.
"""

from __future__ import annotations

import http.client
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from urllib.parse import urlencode

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from basstler.plan_site.local_server import LocalSiteServer, ReleaseUpdateField
from basstler.plan_site.local_site import LocalSite
from basstler.plan_site.private_day.day_chooser import DayChooser, RefreshedDayChooser
from basstler.plan_site.private_day.private_day_panel import (
    CHOOSING_TEXT,
    NOT_CHOSEN_TEXT,
    PrivateDayAttribute,
)
from basstler.plan_site.private_day.task_actions import AnsweringLabel, QuietLabel
from basstler.text_file import TextFile

from basstler_testing.constants.paths import BrowserScript

from .private_day_making import RefreshedMorning
from .test_answering_on_the_local_site import WHY_THESE, DayBuild, card_of, line_of
from .test_local_server import answering
from .test_local_site import SettableClock, run_at_once
from .test_private_hub import PHONE_WIDTH, names_of, show_recommended
from .test_review_command import (
    WITH_PULL_REQUEST,
    choices_of,
    copied_by,
    expected,
)

TODAY = "aside.today"
"""
What finds the day on the page.
"""


@dataclass(frozen=True, kw_only=True)
class HeldDayChooser(DayChooser):
    """
    Chooses as another chooser does, once it is let go.
    """

    chooser: DayChooser
    """
    The other one.
    """

    is_let_go: threading.Event = field(default_factory=threading.Event)
    """
    Whether it may choose.
    """

    def choose(self) -> bool:
        assert self.is_let_go.wait(timeout=10)
        return self.chooser.choose()


@dataclass(frozen=True, kw_only=True)
class RefusingDayChooser(DayChooser):
    """
    Finds nothing to choose from.
    """

    def choose(self) -> bool:
        return False


@pytest.fixture
def refreshed(tmp_path: Path) -> RefreshedMorning:
    """
    A morning with more useful tasks than its list of two has places.
    """
    return RefreshedMorning.in_folder(folder=tmp_path)


@pytest.fixture
def server(refreshed: RefreshedMorning, tmp_path: Path) -> Iterator[LocalSiteServer]:
    """
    The served site, choosing their day again after an answer.
    """
    server = LocalSiteServer(
        site=LocalSite(
            site_build=DayBuild(place=refreshed.place),
            directory=tmp_path / "builds",
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        answer_desk=refreshed.desk,
        day_chooser=RefreshedDayChooser(place=refreshed.place),
    )
    with answering(server):
        yield server


@pytest.fixture
def page(server: LocalSiteServer, browser_page: Page) -> Page:
    """
    A browser that reaches the site.
    """
    browser_page.route(f"{server.url}**", lambda route: route.continue_())
    return browser_page


def listed_on(page: Page) -> Locator:
    """
    :param page: The hub page.
    :return: The tasks of the day that are not answered.
    """
    return page.locator(f"{TODAY} [{PrivateDayAttribute.WORK}]:visible")


def later(card: Locator) -> Locator:
    """
    :param card: A task.
    :return: Its button that puts it off.
    """
    return card.get_by_role("button", name=QuietLabel.LATER)


# %% filling the place


def test_another_task_comes_in_without_a_reload(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    After the others, with the line and its Undo where the answered task stood.
    """
    page.goto(server.url)
    loads = []
    page.on("load", lambda loaded: loads.append(loaded.url))
    before = refreshed.day.today

    later(card_of(page, before[1])).click()

    expect(listed_on(page)).to_have_count(len(before))
    expect(card_of(page, before[1])).to_have_count(0)
    names = names_of(listed_on(page))
    assert names == refreshed.names
    assert names[:2] == [before[0].written_name, before[2].written_name]
    line = page.locator(".do-now").get_by_text(line_of(before[1], QuietLabel.LATER))
    expect(line).to_be_visible()
    assert loads == []


def test_the_page_says_that_the_list_is_being_chosen(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    In the line of the answer, until the day is there.
    """
    server.day_chooser = held = HeldDayChooser(chooser=server.day_chooser)
    page.goto(server.url)

    later(card_of(page, refreshed.day.today[0])).click()

    note = page.get_by_text(CHOOSING_TEXT)
    expect(note).to_be_visible()
    held.is_let_go.set()
    expect(note).to_have_count(0)


def test_undo_gives_the_same_day_back(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    In its order, without the line.
    """
    page.goto(server.url)
    before = refreshed.day.today
    later(card_of(page, before[0])).click()
    expect(card_of(page, before[0])).to_have_count(0)

    page.get_by_role("button", name=AnsweringLabel.UNDO).click()

    expect(card_of(page, before[0]).first).to_be_visible()
    assert names_of(listed_on(page)) == [task.written_name for task in before]
    expect(page.locator(f"[{PrivateDayAttribute.ANSWERED}]")).to_have_count(0)


def test_what_came_in_can_be_answered_too(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    Both lines stay.
    """
    page.goto(server.url)
    first, *_ = refreshed.day.today
    later(card_of(page, first)).click()
    expect(card_of(page, first)).to_have_count(0)
    came_in = refreshed.day.today[-1]

    later(page.locator(TODAY).locator(card_of(page, came_in))).click()

    expect(page.locator(TODAY).locator(card_of(page, came_in))).to_have_count(0)
    for task in (first, came_in):
        expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_be_visible()


def test_a_task_is_shown_once_when_it_came_in_from_the_other_tab(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    Its card among the recommended ones is hidden, also on a page opened anew.
    """
    page.goto(server.url)
    first, *_ = refreshed.day.today
    later(card_of(page, first)).click()
    expect(card_of(page, first)).to_have_count(0)
    came_in = refreshed.day.today[-1]

    for _ in range(2):
        show_recommended(page)
        expect(page.locator(".hub-main").locator(card_of(page, came_in))).to_be_hidden()
        page.goto(server.url)


# %% when no day comes


def test_an_answer_is_kept_when_no_day_can_be_chosen(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    The others stay, and the line says to press Refresh.
    """
    server.day_chooser = RefusingDayChooser()
    page.goto(server.url)
    first, *others = refreshed.day.today

    later(card_of(page, first)).click()

    expect(page.get_by_text(NOT_CHOSEN_TEXT)).to_be_visible()
    expect(page.get_by_text(line_of(first, QuietLabel.LATER))).to_be_visible()
    assert names_of(listed_on(page)) == [task.written_name for task in others]


# %% two presses


def test_an_older_day_never_replaces_a_newer_one(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    The day of the first of two quick presses arrives last.
    """
    held: list[Route] = []

    def hold_the_first(route: Route) -> None:
        """
        :param route: A request for a day.
        """
        if held:
            route.continue_()
        else:
            held.append(route)

    page.route(f"**{LocalSiteServer.private_day_path}", hold_the_first)
    page.goto(server.url)
    first, second, *_ = refreshed.day.today
    later(card_of(page, first)).click()
    expect(page.get_by_text(CHOOSING_TEXT)).to_be_visible()

    later(card_of(page, second)).click()
    expect(page.get_by_text(CHOOSING_TEXT)).to_have_count(0)
    names = names_of(listed_on(page))
    with page.expect_response(f"**{LocalSiteServer.private_day_path}"):
        held[0].fulfill(body=f'<aside class="{TODAY}"></aside>')

    assert names_of(listed_on(page)) == names == refreshed.names
    assert {first.written_name, second.written_name}.isdisjoint(names)
    for task in (first, second):
        expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_be_visible()


# %% a page opened again


def test_a_page_opened_again_shows_the_day_as_it_is(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    With the answer in the fold, whose Undo brings the task back.
    """
    page.goto(server.url)
    before = refreshed.day.today
    later(card_of(page, before[0])).click()
    expect(card_of(page, before[0])).to_have_count(0)

    page.goto(server.url)
    assert names_of(listed_on(page)) == refreshed.names
    page.get_by_text("Answered today: 1").click()
    page.get_by_role("button", name=AnsweringLabel.UNDO).click()

    expect(card_of(page, before[0])).to_be_visible()
    assert names_of(listed_on(page)) == [task.written_name for task in before]


def test_an_answer_given_while_the_day_was_made_fills_its_place_too(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    Once the page is opened.
    """
    first, *_ = refreshed.day.today
    refreshed.store(task=first, label=QuietLabel.LATER)

    page.goto(server.url)

    expect(card_of(page, first)).to_have_count(0)
    assert first.written_name not in refreshed.names


# %% what the rest of the page keeps


def test_what_is_open_and_typed_stays(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning
):
    """
    A remark begun while the day is chosen, with the cursor in it.
    """
    server.day_chooser = held = HeldDayChooser(chooser=server.day_chooser)
    page.goto(server.url)
    page.locator(WHY_THESE).locator("summary").click()
    later(card_of(page, refreshed.day.today[0])).click()
    remark = page.get_by_label(refreshed.day.list_reasons.remark.explanation)
    remark.fill("Fewer revi")

    held.is_let_go.set()

    expect(page.get_by_text(CHOOSING_TEXT)).to_have_count(0)
    expect(remark).to_have_value("Fewer revi")
    expect(remark).to_be_focused()


@pytest.mark.parametrize("width", [PHONE_WIDTH, 1280])
def test_the_filled_day_fits_the_page(
    server: LocalSiteServer, page: Page, refreshed: RefreshedMorning, width: int
):
    """
    With the note, and after it.
    """
    server.day_chooser = held = HeldDayChooser(chooser=server.day_chooser)
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(server.url)
    later(card_of(page, refreshed.day.today[0])).click()
    note = page.get_by_text(CHOOSING_TEXT)
    expect(note).to_be_visible()
    fits = TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read()
    assert page.evaluate(fits)

    held.is_let_go.set()

    expect(note).to_have_count(0)
    assert page.evaluate(fits)


# %% who may ask for a day


def ask_for_day(server: LocalSiteServer, *, token: str, origin: str) -> HTTPStatus:
    """
    :param server: A server.
    :param token: The token posted.
    :param origin: The page the post says it came from.
    :return: The status of its answer.
    """
    connection = http.client.HTTPConnection(*server.server_address)
    connection.request(
        "POST",
        LocalSiteServer.private_day_path,
        body=urlencode({ReleaseUpdateField.TOKEN: token}),
        headers={"Origin": origin},
    )
    status = HTTPStatus(connection.getresponse().status)
    connection.close()
    return status


def test_only_the_sites_own_page_gets_the_day(server: LocalSiteServer):
    """
    The day holds private titles.
    """
    own = server.url.rstrip("/")

    assert ask_for_day(server, token=server.form_token, origin=own) is HTTPStatus.OK
    assert ask_for_day(server, token="forged", origin=own) is HTTPStatus.FORBIDDEN
    assert (
        ask_for_day(server, token=server.form_token, origin="http://elsewhere.example")
        is HTTPStatus.FORBIDDEN
    )


# %% reviewing what came in


def test_review_works_in_a_day_put_in_the_old_ones_place(
    page: Page, server: LocalSiteServer
):
    """
    After an answer chose the day again.
    """
    page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    page.goto(server.url)
    work = PrivateDayAttribute.WORK
    [first, *_] = [
        card
        for card in listed_on(page).all()
        if card.get_attribute(work) != WITH_PULL_REQUEST
    ]
    before = page.locator(TODAY).element_handle()
    later(first).click()
    page.wait_for_function("element => !element.isConnected", arg=before)
    shown = page.locator(f'{TODAY} [{work}="{WITH_PULL_REQUEST}"]')

    assert copied_by(page, choices_of(shown)) == expected(
        "owner/repo#41", values=True, agents=True
    )
