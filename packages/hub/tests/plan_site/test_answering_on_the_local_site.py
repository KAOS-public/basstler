"""
Tests for answering the owner's own day on the locally served site: what a press stores
and shows, that it can be taken back, and that only the site's own page may answer.
"""

from __future__ import annotations

import http.client
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from urllib.parse import urlencode

import pytest
from playwright.sync_api import Locator, Page, expect

from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.cards import PlanTimeAttribute
from basstler.plan_site.hub_page import SiteStylesheet
from basstler.plan_site.local_server import LocalSiteServer, ReleaseUpdateField
from basstler.plan_site.local_site import (
    LocalBuildAttribute,
    LocalSite,
    SiteBuild,
)
from basstler.plan_site.private_day.answer_desk import (
    AnswerDesk,
    PostedAnswer,
    PostedAnswerField,
)
from basstler.plan_site.private_day.goal_question import ANSWER_LABELS, GoalQuestion
from basstler.plan_site.private_day.offered_answers import OfferedOption
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_day_panel import (
    NOT_SAVED_TEXT,
    TAKEN_BACK_TEXT,
    PrivateDayAttribute,
)
from basstler.plan_site.private_day.private_place import (
    PrivateDayFolder,
    ReplacedDay,
)
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_day.task_actions import (
    ActionLabel,
    AnsweringLabel,
    QuietLabel,
)
from basstler.recommender.page_answers import GoalCannotBeMetOption
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackDocument,
    QuestionAnswerDocument,
    RemarkDocument,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import BrowserScript

from .private_day_making import MONDAY, PrivateMorning
from .test_local_server import answering, request
from .test_local_site import (
    HeldRebuilds,
    NumberedBuild,
    SettableClock,
    run_at_once,
)
from .test_private_hub import (
    LOW_TARGETS,
    PHONE_WIDTH,
    hub_page,
    show_recommended,
)

GOAL_QUESTION = ".goal-question"
"""
What finds the question about a goal.
"""

WHY_THESE = ".why-these"
"""
What finds why the day is as it is.
"""

OTHER_PAGE = "repository"
"""
The folder of a page beside the hub's.
"""


@dataclass(kw_only=True)
class DayBuild(SiteBuild):
    """
    Writes a hub page showing the day a folder holds, and a page beside it.
    """

    place: PrivateDayFolder
    """
    The folder.
    """

    def build(self, *, output: Path) -> None:
        other_page = output / OTHER_PAGE
        other_page.mkdir(parents=True)
        for file, text in (
            (output / SiteFile.PAGE, hub_page(self.place.read_day())),
            (output / "site.css", SiteStylesheet().render()),
            (other_page / SiteFile.PAGE, "<body>a repository</body>"),
        ):
            TextFile(path=file).write(text=text)


@pytest.fixture
def day(tmp_path: Path) -> PrivateDay:
    """
    An invented person's day.
    """
    return PrivateMorning.in_folder(folder=tmp_path).day_with_answers


@pytest.fixture
def place(tmp_path: Path, day: PrivateDay) -> PrivateDayFolder:
    """
    Their private folder, holding the day.
    """
    place = PrivateDayFolder(private_folder=tmp_path / "private")
    place.write_day(day=day)
    return place


@pytest.fixture
def server(place: PrivateDayFolder, tmp_path: Path) -> Iterator[LocalSiteServer]:
    """
    The served site, keeping their answers.
    """
    server = LocalSiteServer(
        site=LocalSite(
            site_build=DayBuild(place=place),
            directory=tmp_path / "builds",
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        answer_desk=AnswerDesk(place=place),
    )
    with answering(server):
        yield server


@pytest.fixture
def open_site(server: LocalSiteServer, browser_page: Page) -> Callable[[], Page]:
    """
    Opens the hub page in a browser.
    """
    browser_page.route(f"{server.url}**", lambda route: route.continue_())

    def open_hub() -> Page:
        """
        :return: The page, as the server sends it now.
        """
        browser_page.goto(server.url)
        return browser_page

    return open_hub


def card_of(page: Page, task: PrivateTask) -> Locator:
    """
    :param page: A page showing a day.
    :param task: A task of it.
    :return: The task there.
    """
    return page.locator(f'[{PrivateDayAttribute.WORK}="{task.written_name}"]')


def path_of(task: PrivateTask, label: str) -> PageDocumentPath:
    """
    :param task: A task.
    :param label: What one of its buttons reads.
    :return: The document it stores.
    """
    [path] = [answer.path for answer in task.answers if answer.label == label]
    return path


def line_of(task: PrivateTask, label: str) -> str:
    """
    :param task: A task.
    :param label: What one of its buttons reads.
    :return: The line that takes the task's place.
    """
    [line] = [answer.confirmation for answer in task.answers if answer.label == label]
    return line


# %% pressing a button


@pytest.mark.parametrize(
    ("label", "sentence"),
    [(QuietLabel.LATER, None), (QuietLabel.DONE, "Four of the five work.")],
    ids=list(QuietLabel),
)
def test_a_task_gives_way_to_one_line_once_the_answer_is_stored(
    open_site: Callable[[], Page],
    day: PrivateDay,
    place: PrivateDayFolder,
    label: QuietLabel,
    sentence: str | None,
):
    """
    The line says what became of it; done asks first what came of the work.
    """
    page = open_site()
    task = day.today[0]
    card = card_of(page, task)

    card.get_by_role("button", name=label, exact=True).click()
    if sentence is not None:
        card.get_by_role("textbox").fill(sentence)
        card.get_by_role("button", name=AnsweringLabel.SAVE).click()

    expect(page.get_by_text(line_of(task, label))).to_be_visible()
    expect(card).to_be_hidden()
    stored = place.read_answer(path=path_of(task, label), kind=FeedbackDocument)
    assert stored is not None
    assert not stored.undone


def test_undo_takes_the_answer_back_and_shows_the_task_again(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    The line is gone.
    """
    page = open_site()
    task = day.today[0]
    card = card_of(page, task)
    card.get_by_role("button", name=QuietLabel.LATER).click()

    page.get_by_role("button", name=AnsweringLabel.UNDO).click()

    expect(card).to_be_visible()
    expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_have_count(0)
    stored = place.read_answer(
        path=path_of(task, QuietLabel.LATER), kind=FeedbackDocument
    )
    assert stored.undone


def test_done_asks_what_came_of_it_first(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    Nothing is stored before it is written; then the line shows it.
    """
    page = open_site()
    task = day.today[0]
    card = card_of(page, task)
    [done] = [answer for answer in task.answers if answer.label == QuietLabel.DONE]

    card.get_by_role("button", name=QuietLabel.DONE).click()
    asked = card.get_by_label("What came of it? A link or one sentence.")
    expect(asked).to_be_focused()
    card.get_by_role("button", name=AnsweringLabel.SAVE).click()
    expect(card).to_be_visible()
    assert place.read_answer(path=done.path, kind=FeedbackDocument) is None

    asked.fill("Four of the five work.")
    card.get_by_role("button", name=AnsweringLabel.SAVE).click()

    expect(page.get_by_text(done.confirmation)).to_contain_text(
        "\u201cFour of the five work.\u201d"
    )
    expect(card).to_be_hidden()
    stored = place.read_answer(path=done.path, kind=FeedbackDocument)
    assert stored.detail.note == "Four of the five work."


def test_a_question_is_shown_as_its_two_answers(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    About work and about a goal.
    """
    page = open_site()
    asked = day.today[-1]

    expect(card_of(page, asked).get_by_role("heading")).to_have_text(asked.heading)
    expect(page.locator(GOAL_QUESTION).get_by_role("heading")).to_have_text(
        day.goal_question.heading
    )


def test_a_task_of_an_area_can_be_put_off_too(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    On the Recommended tab.
    """
    page = open_site()
    show_recommended(page)
    task = day.other_tasks[0].tasks[0]

    card_of(page, task).get_by_role("button", name=QuietLabel.LATER).click()

    expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_be_visible()


def test_an_option_of_a_question_is_stored(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    Its work is kept.
    """
    page = open_site()
    task = day.today[-1]

    card_of(page, task).get_by_role("button", name=ActionLabel.KEEP).click()

    expect(page.get_by_text(line_of(task, ActionLabel.KEEP))).to_be_visible()
    assert (
        place.read_answer(
            path=path_of(task, ActionLabel.KEEP), kind=QuestionAnswerDocument
        )
        is not None
    )


def test_an_answer_to_the_day_before_hides_its_task_on_the_new_day(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    Whose buttons are named after another day; Undo shows the task again.
    """
    task = day.today[0]
    place.write_replaced_day(
        replaced=ReplacedDay(
            day=day, collected_at=datetime.now(UTC) - timedelta(hours=1)
        ),
        replaced_by=MONDAY + timedelta(days=1),
    )
    renamed = tuple(replace(shown, answers=()) for shown in day.today)
    place.write_day(day=replace(day, day=MONDAY + timedelta(days=1), today=renamed))
    AnswerDesk(place=place).take(
        posted=PostedAnswer(answer=path_of(task, QuietLabel.LATER).text)
    )

    page = open_site()

    expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_be_visible()
    expect(card_of(page, task)).to_be_hidden()
    page.get_by_role("button", name=AnsweringLabel.UNDO).click()
    expect(card_of(page, task)).to_be_visible()


def test_a_page_opened_again_still_shows_the_line(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    With Undo.
    """
    task = day.today[0]
    page = open_site()
    card_of(page, task).get_by_role("button", name=QuietLabel.LATER).click()
    expect(page.get_by_role("button", name=AnsweringLabel.UNDO)).to_be_visible()

    open_site()

    expect(page.get_by_text(line_of(task, QuietLabel.LATER))).to_be_visible()
    expect(card_of(page, task)).to_be_hidden()
    page.get_by_role("button", name=AnsweringLabel.UNDO).click()
    expect(card_of(page, task)).to_be_visible()


def test_a_task_stays_when_the_server_refuses_the_answer(
    open_site: Callable[[], Page],
    day: PrivateDay,
    place: PrivateDayFolder,
):
    """
    A newer day no longer offers it; one short line says so.
    """
    page = open_site()
    task = day.today[0]
    place.write_day(day=replace(day, today=day.today[1:]))
    card = card_of(page, task)

    card.get_by_role("button", name=QuietLabel.LATER).click()

    expect(card.get_by_role("alert")).to_have_text(NOT_SAVED_TEXT)
    expect(card).to_be_visible()


# %% a question about a goal


def test_a_goals_question_is_answered_with_a_press(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    It gives way as a task does.
    """
    page = open_site()
    asked = page.locator(GOAL_QUESTION)
    expect(asked).to_contain_text(day.goal_question.title)
    [yes, *_] = day.goal_question.answers

    asked.get_by_role("button", name=yes.label).click()

    expect(page.get_by_text(yes.confirmation)).to_be_visible()
    expect(asked).to_be_hidden()


@pytest.mark.parametrize(
    ("option", "need", "given"),
    [
        (GoalCannotBeMetOption.LEAVE_OUT, AnswerNeed.SENTENCE, "the last chapter"),
        (
            GoalCannotBeMetOption.OTHER_DAY,
            AnswerNeed.DAY,
            (MONDAY + timedelta(days=30)).isoformat(),
        ),
    ],
)
def test_an_answer_that_needs_more_asks_for_it_first(
    open_site: Callable[[], Page],
    day: PrivateDay,
    place: PrivateDayFolder,
    option: GoalCannotBeMetOption,
    need: AnswerNeed,
    given: str,
):
    """
    A sentence or a day.
    """
    path = PageDocumentPath(
        collection=PageCollection.QUESTION_ANSWERS, identifier="goal--exam"
    )
    answer = OfferedOption(
        path=path,
        label=ANSWER_LABELS[option],
        confirmation="Saved: the exam",
        explanation="What to change",
        option=option,
        needs=need,
    )
    question = GoalQuestion(title="the exam", text="What gives?", answers=(answer,))
    place.write_day(day=replace(day, goal_question=question))
    page = open_site()
    asked = page.locator(GOAL_QUESTION)
    asked.get_by_role("button", name=answer.label).click()
    expect(asked).to_be_visible()

    asked.get_by_label(answer.explanation).fill(given)
    asked.get_by_role("button", name=AnsweringLabel.SAVE).click()

    expect(page.get_by_text(answer.confirmation)).to_be_visible()
    stored = place.read_answer(path=path, kind=QuestionAnswerDocument)
    assert given == (stored.note if need is AnswerNeed.SENTENCE else f"{stored.day}")


# %% more, less and what to change


def test_a_wish_gives_way_to_its_line_until_undo(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    Also on a page opened anew; Undo shows both buttons again.
    """
    page = open_site()
    page.locator(WHY_THESE).locator("summary").click()
    _, less = day.list_reasons.areas[0].wishes
    buttons = page.locator(".area-wishes").first
    line = page.locator(WHY_THESE).get_by_role("status")

    buttons.get_by_role("button", name=less.label, exact=True).click()
    expect(line).to_contain_text(less.confirmation)
    open_site()
    page.locator(WHY_THESE).locator("summary").click()
    expect(line).to_contain_text(less.confirmation)
    expect(buttons).to_be_hidden()

    line.get_by_role("button", name=AnsweringLabel.UNDO).click()
    expect(line).to_have_count(0)
    expect(buttons).to_be_visible()


def test_a_day_takes_several_remarks_each_with_its_own_undo(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    The field is there again after each, also on a page opened anew; undo of the first
    leaves the others.
    """
    page = open_site()
    remark = day.list_reasons.remark
    field = page.get_by_label(remark.explanation)
    lines = page.locator(WHY_THESE).get_by_role("status")
    said = ("Fewer reviews.", "A walk at noon.", "Tea.")
    for count, words in enumerate(said, start=1):
        open_site()
        page.locator(WHY_THESE).locator("summary").click()
        field.fill(words)
        field.press("Enter")
        expect(lines).to_have_count(count)
        expect(field).to_have_value("")

    lines.filter(has_text=said[0]).get_by_role(
        "button", name=AnsweringLabel.UNDO
    ).click()

    expect(lines).to_have_count(2)
    stored = [
        place.read_answer(path=remark.numbered(number=number).path, kind=RemarkDocument)
        for number, _ in enumerate(said, start=1)
    ]
    assert [(kept.text, kept.undone) for kept in stored] == [
        (said[0], True),
        (said[1], False),
        (said[2], False),
    ]


# %% how it looks


@pytest.mark.parametrize("width", [PHONE_WIDTH, 1280])
def test_a_line_fits_a_phone_and_can_be_pressed(
    open_site: Callable[[], Page], day: PrivateDay, width: int
):
    """
    Undo is as high as every other button.
    """
    page = open_site()
    page.set_viewport_size({"width": width, "height": 900})
    card_of(page, day.today[0]).get_by_role("button", name=QuietLabel.LATER).click()
    expect(page.get_by_role("button", name=AnsweringLabel.UNDO)).to_be_visible()

    assert page.evaluate(TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read())
    if width == PHONE_WIDTH:
        assert page.evaluate(TextFile(path=LOW_TARGETS).read()) == []


# %% who may answer


def post_answer(
    server: LocalSiteServer, answer: str, token: str, origin: str | None
) -> tuple[HTTPStatus, str]:
    """
    :param server: A server.
    :param answer: The answer posted.
    :param token: The token posted with it.
    :param origin: The page the post says it came from, ``None`` for none.
    :return: The status and the body of the answer to it.
    """
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if origin is not None:
        headers["Origin"] = origin
    connection = http.client.HTTPConnection(*server.server_address)
    connection.request(
        "POST",
        LocalSiteServer.private_answers_path,
        body=urlencode(
            {ReleaseUpdateField.TOKEN: token, PostedAnswerField.ANSWER: answer}
        ),
        headers=headers,
    )
    response = connection.getresponse()
    body = response.read().decode()
    connection.close()
    return HTTPStatus(response.status), body


def test_an_answer_from_the_page_is_answered_with_its_line(
    server: LocalSiteServer, day: PrivateDay
):
    """
    As plain text.
    """
    answer = day.today[0].answers[0]

    assert post_answer(
        server, answer.identifier, server.form_token, server.url.rstrip("/")
    ) == (HTTPStatus.OK, answer.confirmation)


@pytest.mark.parametrize(
    ("token", "origin"),
    [("forged", "own"), ("own", None), ("own", "http://elsewhere.example")],
)
def test_an_answer_not_from_the_page_is_refused(
    server: LocalSiteServer,
    place: PrivateDayFolder,
    day: PrivateDay,
    token: str,
    origin: str | None,
):
    """
    And nothing is stored.
    """
    answer = day.today[0].answers[0]
    status, _ = post_answer(
        server,
        answer.identifier,
        server.form_token if token == "own" else token,
        server.url.rstrip("/") if origin == "own" else origin,
    )

    assert status == HTTPStatus.FORBIDDEN
    assert place.read_answer(path=answer.path, kind=FeedbackDocument) is None


def test_a_server_without_a_private_folder_takes_no_answer(
    server: LocalSiteServer, day: PrivateDay
):
    """
    There is nothing to keep it.
    """
    server.answer_desk = None
    status, _ = post_answer(
        server,
        day.today[0].answers[0].identifier,
        server.form_token,
        server.url.rstrip("/"),
    )
    assert status == HTTPStatus.NOT_FOUND


def test_only_the_hub_page_learns_of_the_answers(
    server: LocalSiteServer, day: PrivateDay
):
    """
    No other page of the site holds a private title.
    """
    answer = day.today[0].answers[0]
    server.answer_desk.take(posted=PostedAnswer(answer=answer.identifier))

    assert PrivateDayAttribute.STANDING_ANSWER in request(server)[1]
    assert (
        PrivateDayAttribute.STANDING_ANSWER
        not in (request(server, path=f"/{OTHER_PAGE}/")[1])
    )


# %% what the day says of itself


def test_the_day_is_named_and_says_once_it_is_over(
    open_site: Callable[[], Page], browser_page: Page
):
    """
    Also on a page that stays open past midnight.
    """
    browser_page.clock.install(
        time=datetime(MONDAY.year, MONDAY.month, MONDAY.day, 23, 50)
    )
    page = open_site()
    line = page.get_by_text("This list is from 21 January. Press Refresh.")
    expect(page.get_by_role("heading", name="Today, 21 January")).to_be_visible()
    expect(line).to_be_hidden()

    page.clock.run_for(timedelta(minutes=15) // timedelta(milliseconds=1))

    expect(line).to_be_visible()


def test_the_page_says_when_its_own_day_was_ranked(
    open_site: Callable[[], Page], day: PrivateDay, place: PrivateDayFolder
):
    """
    The ranking of a later build beside it is neither named nor offered.
    """
    ranked_at = day.ranked_at - timedelta(days=2)
    place.write_day(day=replace(day, ranked_at=ranked_at))

    page = open_site()

    expect(
        page.locator(f".ranking-strip time[{PlanTimeAttribute.REFRESHED}]")
    ).to_have_attribute("datetime", ranked_at.isoformat())


def test_there_is_one_refresh_and_no_error_on_the_page(
    open_site: Callable[[], Page], browser_page: Page
):
    """
    The one that makes the day.
    """
    errors = []
    browser_page.on("pageerror", lambda error: errors.append(error.message))

    page = open_site()
    page.wait_for_load_state("networkidle")

    expect(page.get_by_role("button", name="Refresh")).to_have_count(1)
    assert errors == []


# %% what was answered before a refresh


@pytest.fixture
def day_after_later(
    server: LocalSiteServer, day: PrivateDay, place: PrivateDayFolder
) -> PrivateDay:
    """
    The served day, made anew without the first task, which was put off before.
    """
    first, *others = day.today
    [later] = [offer for offer in first.answers if offer.label == QuietLabel.LATER]
    server.answer_desk.take(posted=PostedAnswer(answer=later.identifier))
    renewed = replace(day, today=tuple(others), answered_earlier=(first.answers,))
    place.write_day(day=renewed)
    return renewed


@pytest.mark.parametrize("width", [PHONE_WIDTH, 1280])
def test_an_answer_from_before_a_refresh_is_folded_with_undo(
    day_after_later: PrivateDay,
    day: PrivateDay,
    open_site: Callable[[], Page],
    place: PrivateDayFolder,
    width: int,
):
    """
    The fold goes with its last answer.
    """
    task = day.today[0]
    page = open_site()
    page.set_viewport_size({"width": width, "height": 900})
    line = page.get_by_text(line_of(task, QuietLabel.LATER))
    expect(line).to_be_hidden()

    page.get_by_text("Answered today: 1").click()
    expect(line).to_be_visible()
    assert page.evaluate(TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read())
    if width == PHONE_WIDTH:
        assert page.evaluate(TextFile(path=LOW_TARGETS).read()) == []
    page.get_by_role("button", name=AnsweringLabel.UNDO).click()

    expect(line).to_have_count(0)
    expect(page.get_by_text("Answered today")).to_be_hidden()
    expect(page.get_by_text(TAKEN_BACK_TEXT)).to_be_visible()
    assert place.read_answer(
        path=path_of(task, QuietLabel.LATER), kind=FeedbackDocument
    ).undone


def test_nothing_is_folded_without_an_earlier_answer(
    open_site: Callable[[], Page], day: PrivateDay
):
    """
    An answer to what the page still shows stays in its place.
    """
    page = open_site()
    card_of(page, day.today[0]).get_by_role("button", name=QuietLabel.LATER).click()
    expect(page.get_by_role("button", name=AnsweringLabel.UNDO)).to_be_visible()

    expect(page.get_by_text("Answered today")).to_be_hidden()


def test_the_fold_goes_when_the_day_ends(
    day_after_later: PrivateDay, open_site: Callable[[], Page], browser_page: Page
):
    """
    Its answers belong to that day.
    """
    after = MONDAY + timedelta(days=1)
    browser_page.clock.install(time=datetime(after.year, after.month, after.day, 1))

    page = open_site()

    expect(page.get_by_text("This list is from 21 January")).to_be_visible()
    expect(page.get_by_text("Answered today")).to_be_hidden()


# %% making the day anew


@dataclass(kw_only=True)
class NextDayBuild(DayBuild):
    """
    Makes a new day before it writes the page, as a refresh of the site does.
    """

    next_day: PrivateDay
    """
    The day it makes.
    """

    def build(self, *, output: Path) -> None:
        self.place.write_day(day=self.next_day)
        super().build(output=output)


@pytest.fixture
def held_refreshes(server: LocalSiteServer) -> HeldRebuilds:
    """
    The rebuilds of :func:`server` once its first page is built, which its waiting pages
    ask about often.
    """
    server.site.refresh()
    held = HeldRebuilds()
    server.site.start_rebuild = held
    server.rebuild_poll_interval = timedelta(milliseconds=50)
    return held


def press_refresh_of_the_day(page: Page) -> None:
    """
    :param page: A page showing a day, whose one Refresh is pressed.
    """
    page.get_by_role("button", name="Refresh").click()


def test_refresh_says_so_and_then_shows_the_new_day(
    server: LocalSiteServer,
    open_site: Callable[[], Page],
    day: PrivateDay,
    place: PrivateDayFolder,
    held_refreshes: HeldRebuilds,
):
    """
    Nobody has to reload the page.
    """
    server.site.requested_build = NextDayBuild(
        place=place, next_day=replace(day, today=day.today[1:])
    )
    page = open_site()

    press_refresh_of_the_day(page)

    note = page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")
    expect(note).to_contain_text("Refreshing\N{HORIZONTAL ELLIPSIS}")
    held_refreshes.run()
    expect(card_of(page, day.today[0])).to_have_count(0)
    expect(card_of(page, day.today[1])).to_be_visible()


def test_a_refresh_that_fails_says_what_failed_and_keeps_the_day(
    server: LocalSiteServer,
    open_site: Callable[[], Page],
    day: PrivateDay,
    held_refreshes: HeldRebuilds,
):
    """
    The day before stays.
    """
    failing = NumberedBuild(failure="Ranking the work failed: no answer")
    server.site.requested_build = failing
    page = open_site()

    press_refresh_of_the_day(page)
    expect(page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")).to_be_visible()
    held_refreshes.run()

    expect(page.locator(f"[{LocalBuildAttribute.REBUILD_FAILURE}]")).to_contain_text(
        failing.failure
    )
    expect(card_of(page, day.today[0])).to_be_visible()


def test_a_refresh_that_failed_is_named_once_until_the_next_one(
    server: LocalSiteServer,
    open_site: Callable[[], Page],
    held_refreshes: HeldRebuilds,
):
    """
    Also on the page of an ordinary build after it.
    """
    failing = NumberedBuild(failure="Ranking the work failed: no answer")
    server.site.requested_build = failing
    server.site.refresh_on_request()
    held_refreshes.run()

    page = open_site()
    expect(page.get_by_text(failing.failure)).to_have_count(1)
    server.site.refresh()
    page = open_site()

    expect(page.locator(f"[{LocalBuildAttribute.REFRESH_FAILURE}]")).to_contain_text(
        failing.failure
    )
    press_refresh_of_the_day(page)
    expect(page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")).to_be_visible()
    expect(page.get_by_text(failing.failure)).to_have_count(0)
