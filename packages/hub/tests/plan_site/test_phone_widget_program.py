"""
Tests of the phone widget's program: what it shows of the site's file, and that every
text, button and tap area has its own place at every size.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from itertools import combinations, product
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, Page

from basstler.plan_site.phone_widget import PhoneWidget, WidgetAction, WidgetTask
from basstler.recommender.work_task import OwnerStep
from basstler.text_file import TextFile

from .widget_phone import (
    PieceKind,
    ScreenPiece,
    SiteReply,
    UsualSize,
    WidgetFile,
    WidgetPhone,
    WidgetScreen,
    WidgetSettings,
    WidgetSize,
    WidgetVisit,
)

# %% the phone and the site's file


@pytest.fixture
def phone(browser_page: Page) -> WidgetPhone:
    """
    The phone each test shows the widget on.
    """
    return WidgetPhone(page=browser_page)


def sample_widget() -> PhoneWidget:
    """
    :return: An invented file as the site publishes it.
    """
    text = TextFile(path=WidgetFile.SAMPLE).read()
    return PhoneWidget.from_json(data=json.loads(text))


@pytest.fixture
def published() -> PhoneWidget:
    """
    The invented file the site publishes.
    """
    return sample_widget()


def tasks_by_description(published: PhoneWidget) -> dict[str, WidgetTask]:
    """
    :param published: The site's file.
    :return: Its tasks, by what a screen reader says of each one's button.
    """
    return {f"{task.actions[0].label}, {task.title}": task for task in published.tasks}


def retitled(published: PhoneWidget, *titles: str) -> PhoneWidget:
    """
    :param published: The site's file.
    :param titles: The new titles of its first tasks.
    :return: The file with only those tasks.
    """
    tasks = [
        dataclasses.replace(task, title=title)
        for task, title in zip(published.tasks, titles, strict=False)
    ]
    return dataclasses.replace(published, tasks=tuple(tasks))


@pytest.fixture
def site_address() -> str:
    """
    The address the program reads, as its one constant holds it.
    """
    return (
        TextFile(path=WidgetFile.PROGRAM)
        .read()
        .partition('const SITE = "')[2]
        .partition('"')[0]
    )


# %% every size, hour and size of letters


def every_size() -> list[WidgetSize]:
    """
    :return: Sizes between the smallest and the largest widget; only a wide one can be
        very low.
    """
    widths = (130, 150, 179, 249, 250, 300, 337, 440, 700)
    heights = (160, 204, 279, 280, 320, 350, 419, 480, 584, 700)
    flat = [
        (width, height) for width in widths if width >= 250 for height in (100, 130)
    ]
    return [
        *(size.value for size in UsualSize),
        *(WidgetSize(*sides) for sides in (*product(widths, heights), *flat)),
    ]


def files_of_every_shape() -> dict[str, PhoneWidget]:
    """
    :return: Files with much and with little to show, and with extreme texts.
    """
    usual = sample_widget()
    first, *_ = usual.tasks
    extreme_titles = (
        "W" * 100,
        "a" + " b" * 49,
        "木" * 60,
        "🌱" * 100,
        "e\u0301\u0327" * 90,
    )
    return {
        "usual": usual,
        "no insight": dataclasses.replace(usual, insight=None),
        "one task": dataclasses.replace(usual, tasks=(first,), insight=None),
        "names alone": dataclasses.replace(
            usual,
            tasks=tuple(
                dataclasses.replace(
                    task,
                    title=f"Feed cat {number}",
                    place="w" * 40,
                    owner_step=OwnerStep.RESOLVE_CONFLICTS,
                )
                for number, task in enumerate(usual.tasks)
            ),
        ),
        "no tasks": dataclasses.replace(
            usual, tasks=(), insight=None, waiting_work_count=0
        ),
        "extreme texts": dataclasses.replace(
            retitled(usual, *extreme_titles), waiting_work_count=100_000
        ),
    }


@dataclasses.dataclass(frozen=True, kw_only=True)
class SweptScreen:
    """
    One screen of the sweep, and what it was made from.
    """

    published: PhoneWidget
    """
    The site's file.
    """

    visit: WidgetVisit
    """
    The look at the widget.
    """

    screen: WidgetScreen
    """
    What the phone showed.
    """

    def __str__(self) -> str:
        """
        The look, so that a failing test names it.
        """
        visit = self.visit
        return (
            f"{visit.size.width}x{visit.size.height}, letters {visit.font_scale}, "
            f"{visit.looked_at:%H:%M}, {len(self.published.tasks)} tasks"
        )


@pytest.fixture(scope="module")
def sweep(browser: Browser) -> list[SweptScreen]:
    """
    Every shape of file at every size, with usual and with large letters, by day and by
    night.
    """
    hours = (datetime(2026, 5, 4, hour, tzinfo=UTC) for hour in (16, 23))
    looks = list(
        product(
            files_of_every_shape().values(), every_size(), (1, 1.25, 1.5), tuple(hours)
        )
    )
    visits = [
        WidgetVisit(
            replies=(SiteReply.publishing(widget=published),),
            size=size,
            font_scale=font_scale,
            looked_at=looked_at,
        )
        for published, size, font_scale, looked_at in looks
    ]
    page = browser.new_page()
    screens = WidgetPhone(page=page).show(visits=visits)
    page.close()
    return [
        SweptScreen(published=published, visit=visit, screen=screen)
        for (published, *_), visit, screen in zip(looks, visits, screens, strict=True)
    ]


def meeting(
    pieces: tuple[ScreenPiece, ...],
) -> Iterator[tuple[ScreenPiece, ScreenPiece]]:
    """
    :param pieces: Pieces of a screen.
    :return: Each two of them that share a place.
    """
    return (
        (one, other) for one, other in combinations(pieces, 2) if one.meets(other=other)
    )


def test_no_text_is_cut_or_leaves_the_widget(sweep: list[SweptScreen]):
    """
    The lowest units stay free, as a phone gives a widget less height than it says.
    """
    wrong = [
        (str(swept), text.text)
        for swept in sweep
        for text in swept.screen.pieces_of(kind=PieceKind.TEXT)
        if text.is_cut
        or text.left < 0
        or text.top < 0
        or text.right > swept.visit.size.width
        or text.foot > swept.visit.size.height - 13
    ]

    assert wrong == []


def test_no_two_texts_meet(sweep: list[SweptScreen]):
    """
    At no size does a text stand on another one.
    """
    wrong = [
        (str(swept), one.text, other.text)
        for swept in sweep
        for one, other in meeting(swept.screen.pieces_of(kind=PieceKind.TEXT))
    ]

    assert wrong == []


def test_no_text_lies_on_a_button_but_its_own(sweep: list[SweptScreen]):
    """
    A button holds its label whole, and no plate covers another text.
    """
    wrong = [
        (str(swept), text.text)
        for swept in sweep
        for plate in swept.screen.pieces_of(kind=PieceKind.PLATE)
        for text in swept.screen.pieces_of(kind=PieceKind.TEXT)
        if text.meets(other=plate) and not text.is_within(other=plate)
    ]

    assert wrong == []


def test_no_robot_stands_on_a_text(sweep: list[SweptScreen]):
    """
    The pictures have a clear edge, so only their middle may not meet a text.
    """
    wrong = [
        (str(swept), text.text)
        for swept in sweep
        for picture in swept.screen.pieces_of(kind=PieceKind.PICTURE)
        for text in swept.screen.pieces_of(kind=PieceKind.TEXT)
        if text.meets(other=inner_part(picture))
    ]

    assert wrong == []


def inner_part(picture: ScreenPiece) -> ScreenPiece:
    """
    :param picture: A picture with a clear edge.
    :return: Its part without a tenth at each side.
    """
    return dataclasses.replace(
        picture,
        left=picture.left + picture.width / 10,
        top=picture.top + picture.height / 10,
        width=picture.width * 0.8,
        height=picture.height * 0.8,
    )


def test_no_screen_holds_more_drawings_than_a_phone_paints(sweep: list[SweptScreen]):
    """
    A phone leaves out drawings where there are more than twelve.
    """
    wrong = [
        str(swept)
        for swept in sweep
        if len(swept.screen.pieces_of(kind=PieceKind.DRAWING)) > 12
    ]

    assert wrong == []


def test_tap_areas_are_large_and_apart(sweep: list[SweptScreen]):
    """
    Each is large enough for a finger, off the widget's edge, and on no other.
    """
    wrong = [
        (str(swept), area.description)
        for swept in sweep
        for areas in [swept.screen.pieces_of(kind=PieceKind.AREA)]
        for area in areas
        if min(area.width, area.height) < 32
        or min(area.left, area.top) < 8
        or area.right > swept.visit.size.width - 8
        or area.foot > swept.visit.size.height - 8
        or any(area.meets(other=other) for other in areas if other is not area)
    ]

    assert wrong == []


def test_no_tap_area_covers_what_it_does_not_open(sweep: list[SweptScreen]):
    """
    A text in an area belongs to what the area opens.
    """
    wrong = [
        (str(swept), swept.screen.pieces[position].description, text.text)
        for swept in sweep
        for text in swept.screen.pieces_of(kind=PieceKind.TEXT)
        for position, area in enumerate(swept.screen.pieces)
        if area.kind is PieceKind.AREA
        and text.meets(other=area)
        and text.holder != position
    ]

    assert wrong == []


def test_a_button_painted_smaller_stays_in_its_tap_area(sweep: list[SweptScreen]):
    """
    A phone that gives 13 units less height paints the widget smaller, but leaves the
    tap areas where they were.
    """
    wrong = [
        (str(swept), area.description)
        for swept in sweep
        for plate in swept.screen.pieces_of(kind=PieceKind.PLATE)
        for area in [swept.screen.pieces[plate.holder]]
        if not middle_when_smaller(
            plate, by=1 - 13 / swept.visit.size.height
        ).is_within(other=area)
    ]

    assert wrong == []


def middle_when_smaller(plate: ScreenPiece, *, by: float) -> ScreenPiece:
    """
    :param plate: The ground of a button.
    :param by: The factor the widget is painted smaller by.
    :return: The point in its middle then.
    """
    return dataclasses.replace(
        plate,
        left=(plate.left + plate.width / 2) * by,
        top=(plate.top + plate.height / 2) * by,
        width=0,
        height=0,
    )


# %% what the buttons open


def test_every_button_opens_the_address_of_its_task(sweep: list[SweptScreen]):
    """
    Each tap area opens exactly the page the file names for what it says.
    """
    wrong = []
    for swept in sweep:
        published = swept.published
        insight = published.insight
        expected = {
            published.see_all.label: published.see_all.url,
            "basstler, all tasks": published.home.url,
            **{
                description: task.actions[0].url
                for description, task in tasks_by_description(published).items()
            },
            **(
                {f"{insight.actions[0].label}, {insight.tip}": insight.actions[0].url}
                if insight
                else {}
            ),
        }
        opened = swept.screen.addresses_by_description
        if not opened.items() <= expected.items():
            wrong.append((str(swept), opened))

    assert wrong == []


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/owner/repository/pull/1",
        "https://claude.ai/code",
        "http://example.github.io/plan-site/meadow/",
        "https://example.github.io/plan-site.evil.example/",
        "https://example.github.io/plan-site/../other/",
        "https://example.github.io/plan-site/%2E%2E/other/",
        "https://example.github.io/plan-site/a page",
        "javascript:alert(1)",
        "",
    ],
)
def test_an_address_off_the_site_counts_as_none(
    phone: WidgetPhone, published: PhoneWidget, address: str
):
    """
    The task keeps its words and loses its button, and the other buttons stay.
    """
    first, *others = published.tasks
    elsewhere = dataclasses.replace(
        first, actions=(WidgetAction(label="Elsewhere", url=address),)
    )
    changed = dataclasses.replace(published, tasks=(elsewhere, *others))
    usual, without = phone.show(
        visits=[WidgetVisit.showing(widget=widget) for widget in (published, changed)]
    )

    assert first.actions[0].url in usual.addresses_by_description.values()
    assert "Elsewhere" not in without.words
    assert without.addresses_by_description.items() == (
        usual.addresses_by_description.items()
        - {(f"{first.actions[0].label}, {first.title}", first.actions[0].url)}
    )


def test_the_insights_button_stands_only_beside_its_whole_tip(sweep: list[SweptScreen]):
    """
    What the button opens can always be read.
    """
    insight = sample_widget().insight
    description = f"{insight.actions[0].label}, {insight.tip}"
    with_button = [
        swept for swept in sweep if description in swept.screen.addresses_by_description
    ]

    assert with_button != []
    assert [
        str(swept)
        for swept in with_button
        if insight.tip not in swept.screen.words_in(description=description)
    ] == []


# %% which tasks show


def test_every_task_is_shown_or_counted(sweep: list[SweptScreen]):
    """
    Where a line names the tasks without a row, it counts all of them.
    """
    wrong = []
    for swept in sweep:
        opened = swept.screen.addresses_by_description
        tasks = tasks_by_description(swept.published)
        shown = len(tasks.keys() & opened.keys())
        if (hidden := hidden_task_count(swept.screen)) is None:
            continue
        if shown + hidden != len(tasks):
            wrong.append((str(swept), shown, hidden))

    assert wrong == []


def hidden_task_count(screen: WidgetScreen) -> int | None:
    """
    :param screen: What the phone shows.
    :return: How many tasks the line under the rows speaks of, or ``None`` with no such
        line.
    """
    for text in screen.pieces_of(kind=PieceKind.TEXT):
        named = 1 if text.text.startswith("Then ") else 0
        if text.text.endswith(" more"):
            return named + int(text.text.split()[-2])
        if named:
            return named
    return None


def test_the_line_under_the_rows_names_a_task_whole_or_not_at_all(
    sweep: list[SweptScreen],
):
    """
    The start of a name is a riddle, so a name without room is only counted.
    """
    wrong = []
    for swept in sweep:
        opened = swept.screen.addresses_by_description
        hidden_titles = {
            task.title
            for description, task in tasks_by_description(swept.published).items()
            if description not in opened
        }
        for text in swept.screen.pieces_of(kind=PieceKind.TEXT):
            _, then, rest = text.text.partition("Then ")
            if then and rest.partition(" · ")[0] not in hidden_titles:
                wrong.append((str(swept), text.text))

    assert wrong == []


@pytest.mark.parametrize(
    "size",
    [
        pytest.param(WidgetSize(249, 204), id="narrow"),
        pytest.param(UsualSize.WIDE.value, id="wide"),
    ],
)
@pytest.mark.parametrize(
    ("title", "line"),
    [
        pytest.param("Feed cat", "Then Feed cat · 1 more", id="has room"),
        pytest.param("Feed the cat " * 7, "2 more", id="has no room"),
    ],
)
def test_the_next_task_is_named_only_where_its_whole_name_has_room(
    phone: WidgetPhone, published: PhoneWidget, size: WidgetSize, title: str, line: str
):
    """
    Both sizes have room for the first task only.
    """
    widget = retitled(published, "Water the fern", title.strip(), "Wind the clock")
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=widget, size=size)])

    texts = [piece.text for piece in screen.pieces_of(kind=PieceKind.TEXT)]
    assert line in texts


@pytest.mark.parametrize(
    "size",
    [
        pytest.param(WidgetSize(*sides), id="{}x{}".format(*sides))
        for sides in (
            (337, 350),
            (337, 376),
            (337, 584),
            (440, 350),
            (179, 419),
            (179, 584),
        )
    ],
)
def test_four_tasks_have_a_button_where_there_is_room(
    phone: WidgetPhone, published: PhoneWidget, size: WidgetSize
):
    """
    Their titles are long, so this is the hardest case.
    """
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=published, size=size)])

    first_four = list(tasks_by_description(published))[:4]
    assert [task for task in first_four if task in screen.addresses_by_description] == (
        first_four
    )


@pytest.mark.parametrize("size", UsualSize)
def test_a_long_title_ends_after_a_whole_word(
    phone: WidgetPhone, published: PhoneWidget, size: UsualSize
):
    """
    The title stands in at most two lines, in letters that can be read.
    """
    title = f"{published.tasks[0].title} and of the dog beside it"
    widget = retitled(published, title)
    [description] = tasks_by_description(widget)
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=widget, size=size.value)])

    shown, _, _ = screen.words_in(description=description).partition("…")
    assert title.startswith(f"{shown[shown.index(title[0]) :]} ")


def test_a_place_is_named_in_words(phone: WidgetPhone, published: PhoneWidget):
    """
    A repository's name has spaces where it had ``_`` and ``-``.
    """
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=published)])

    assert "umbrella-cloakroom" in {task.place for task in published.tasks}
    assert "umbrella cloakroom · start it" in screen.words


# %% no task, no file, no network


@pytest.mark.parametrize("size", UsualSize)
def test_an_empty_day_says_so_kindly(
    phone: WidgetPhone, published: PhoneWidget, size: UsualSize
):
    """
    Before the first load the widget says something else than on a day with no task.
    """
    empty = dataclasses.replace(published, tasks=(), insight=None)
    before, after = phone.show(
        visits=[
            WidgetVisit(size=size.value, replies=replies)
            for replies in ((), (SiteReply.publishing(widget=empty),))
        ]
    )

    assert "On its way The tasks come soon." in before.words
    assert "Nothing to do Enjoy the garden." in after.words


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(SiteReply(status=0), id="no network"),
        pytest.param(SiteReply(status=404), id="no file"),
        pytest.param(SiteReply(text="<html>"), id="a page instead of the file"),
        pytest.param(SiteReply(text="null"), id="nothing in it"),
        pytest.param(SiteReply(text='{"tasks": []}'), id="no time"),
        pytest.param(SiteReply(text='{"at": "2026-05-04T05:30:00Z"}'), id="no tasks"),
    ],
)
def test_a_failed_load_keeps_the_last_good_state(
    phone: WidgetPhone, published: PhoneWidget, reply: SiteReply
):
    """
    The load fails, so that the phone can say so, and the widget stays as it was.
    """
    good = SiteReply.publishing(widget=published)
    before, after = phone.show(
        visits=[WidgetVisit(replies=(good,)), WidgetVisit(replies=(good, reply))]
    )

    assert (before.failures, after.failures) == (0, 1)
    assert after.pieces == before.pieces


@pytest.mark.parametrize("size", UsualSize)
def test_old_tasks_say_how_old_they_are(
    phone: WidgetPhone, published: PhoneWidget, size: UsualSize
):
    """
    Two days may pass over a weekend; from then on the age stands beside the tasks.
    """
    fresh, old = phone.show(
        visits=[
            WidgetVisit.showing(
                widget=published,
                size=size.value,
                looked_at=published.built_at + age,
            )
            for age in (timedelta(days=2), timedelta(days=3, hours=1))
        ]
    )

    assert "days old" not in fresh.words
    assert "3 days old" in old.words


def test_wrong_kinds_of_values_do_no_harm(phone: WidgetPhone):
    """
    Each value that is not of its kind counts as none.
    """
    odd = {
        "at": "2026-05-04T05:30:00Z",
        "tasks": [
            None,
            7,
            "x",
            {"title": 5},
            {"title": "Feed the fish", "actions": {}},
        ],
        "waiting": "many",
        "more": [],
        "home": None,
        "insight": {"text": ["?"]},
    }

    [screen] = phone.show(
        visits=[WidgetVisit(replies=(SiteReply(text=json.dumps(odd)),))]
    )

    assert screen.failures == 0
    assert "Feed the fish" in screen.words
    assert screen.addresses_by_description == {}


# %% the robot's day


@pytest.mark.parametrize(
    ("hour", "scenes"),
    [
        (0, {"sleep"}),
        (5, {"sleep"}),
        (6, {"stretch", "water"}),
        (9, {"review", "code"}),
        (12, {"tea", "bird"}),
        (15, {"build", "read"}),
        (19, {"knitting", "write", "think"}),
        (22, {"sleep"}),
    ],
)
def test_the_robot_follows_the_hour_and_the_day(
    phone: WidgetPhone, published: PhoneWidget, hour: int, scenes: set[str]
):
    """
    Within a week the robot does everything it does at an hour, and says another line on
    each day.
    """
    start = datetime(2026, 5, 4, hour, 30, tzinfo=UTC)
    looks = [start + timedelta(days=day) for day in range(6)]
    screens = phone.show(
        visits=[
            WidgetVisit.showing(
                widget=dataclasses.replace(published, built_at=looked_at),
                looked_at=looked_at,
            )
            for looked_at in looks
        ]
    )

    assert {screen.scene for screen in screens} == scenes
    assert len({screen.words for screen in screens}) == (
        1 if scenes == {"sleep"} else 6
    )


def test_the_widget_changes_when_the_robot_does_something_else(
    phone: WidgetPhone, published: PhoneWidget
):
    """
    Seen at ten in the morning, over the next day.
    """
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=published)])

    assert [change.hour for change in screen.changes] == [12, 15, 19, 22, 6, 9]


def test_every_picture_shown_exists_and_every_picture_is_shown(
    phone: WidgetPhone, published: PhoneWidget
):
    """
    Every palette has each picture the widget asks for within a week, and no other.
    """
    start = datetime(2026, 5, 4, tzinfo=UTC)
    palettes = [path for path in WidgetFile.PICTURES.iterdir() if path.is_dir()]
    screens = phone.show(
        visits=[
            WidgetVisit(
                replies=(SiteReply.publishing(widget=published),),
                looked_at=start + timedelta(hours=hours),
                settings=WidgetSettings(
                    colours=palette.name.replace("-", " ").capitalize()
                ),
            )
            for palette in palettes
            for hours in range(0, 7 * 24, 3)
        ]
    )

    shown = {
        picture.address.partition("/main/assets/phone-widget/")[2]
        for screen in screens
        for picture in screen.pieces_of(kind=PieceKind.PICTURE)
    }
    stored = {
        picture.relative_to(WidgetFile.PICTURES).as_posix()
        for picture in WidgetFile.PICTURES.glob("*/*.png")
    }
    assert shown == stored


# %% the lock screen


def test_the_lock_screen_names_the_next_task_and_counts_all(
    phone: WidgetPhone, published: PhoneWidget
):
    """
    Before the first load it names none.
    """
    before, after = phone.show(
        visits=[
            WidgetVisit(),
            WidgetVisit.showing(widget=published),
        ]
    )
    first = published.tasks[0]

    assert (before.circle, before.rectangle) == (("0",), ("Now", "On its way"))
    assert after.circle == (str(len(published.tasks)),)
    assert after.rectangle[0] == first.owner_step
    assert first.title.startswith(after.rectangle[1].removesuffix("…"))


# %% the one address to replace


def test_replacing_the_one_address_moves_the_widget_to_another_site(
    browser_page: Page, published: PhoneWidget, site_address: str
):
    """
    The program then asks the other site, and opens only its pages.
    """
    program = TextFile(path=WidgetFile.PROGRAM).read()
    other_site = "https://garden.example/plans/"
    assert program.count(site_address) == 1
    moved = WidgetPhone(
        page=browser_page, program=program.replace(site_address, other_site)
    )
    there = PhoneWidget.from_json(
        data=json.loads(
            json.dumps(published.to_json()).replace(site_address, other_site)
        )
    )

    at_home, elsewhere = moved.show(
        visits=[WidgetVisit.showing(widget=widget) for widget in (there, published)]
    )

    assert at_home.asked == (f"{other_site}phone-widget.json",)
    assert at_home.addresses_by_description[there.see_all.label] == there.see_all.url
    assert elsewhere.addresses_by_description == {}


def test_the_phone_may_reach_the_site_and_the_pictures_only(
    phone: WidgetPhone, published: PhoneWidget, site_address: str
):
    """
    The manifest names exactly the hosts the program uses.
    """
    [screen] = phone.show(visits=[WidgetVisit.showing(widget=published)])
    [picture, *_] = screen.pieces_of(kind=PieceKind.PICTURE)
    manifest = json.loads(TextFile(path=WidgetFile.MANIFEST).read())

    assert manifest["hosts"] == [
        urlsplit(address).hostname for address in (site_address, picture.address)
    ]


def test_the_program_is_small_enough_for_the_app():
    """
    The Claude app takes at most 64 KB of code.
    """
    assert len(TextFile(path=WidgetFile.PROGRAM).read().encode()) <= 64 * 1024
