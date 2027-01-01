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
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, Page

from basstler.plan_site.phone_widget import PhoneWidget, WidgetAction, WidgetTask
from basstler.recommender.work_task import OwnerStep
from basstler.text_file import TextFile

from .widget_phone import (
    Paint,
    PieceKind,
    ScreenPiece,
    SiteReply,
    UsualSize,
    VisibleBand,
    WidgetFile,
    WidgetPhone,
    WidgetScreen,
    WidgetSettings,
    WidgetSize,
    WidgetVisit,
    relative_luminance,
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
    :return: Sizes between the smallest and the largest widget, the low ones close
        together, as every few units bring another part.
    """
    widths = (130, 150, 179, 214, 249, 250, 299, 300, 337, 440, 700)
    low = range(99, 201, 5)
    high = (204, 249, 250, 279, 280, 320, 350, 419, 480, 584, 700)
    return [
        *(size.value for size in UsualSize),
        *(
            WidgetSize(width=width, height=height)
            for width, height in product(widths, (*low, *high))
        ),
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
    endless_button = WidgetAction(
        label="Resume the work on all of the kites", url=first.actions[0].url
    )
    return {
        "usual": usual,
        "old and without an insight": dataclasses.replace(
            usual, built_at=usual.built_at - timedelta(days=4), insight=None
        ),
        "a long button": dataclasses.replace(
            usual,
            tasks=(
                dataclasses.replace(first, actions=(endless_button,)),
                *usual.tasks[1:],
            ),
        ),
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
    Every shape of file at every size, with usual and with large letters, by day and, at
    the sizes that have room for more than the robot's sleep, by night.
    """
    day, night = (datetime(2026, 5, 4, hour, tzinfo=UTC) for hour in (16, 23))
    looks = [
        (published, size, font_scale, looked_at)
        for published, size, font_scale in product(
            files_of_every_shape().values(), every_size(), (1, 1.15, 1.3, 1.5)
        )
        for looked_at in ((day, night) if size.height > 200 else (day,))
    ]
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


@pytest.fixture(scope="module")
def visible_bands(browser: Browser) -> dict[str, tuple[VisibleBand, ...]]:
    """
    Where each picture of the robot and its chick is visible, by the picture's name.
    """
    page = browser.new_page()
    phone = WidgetPhone(page=page)
    bands = {
        picture.stem: phone.visible_bands(picture=picture)
        for picture in (WidgetFile.PICTURES / "sea-glass").glob("*.png")
    }
    page.close()
    return bands


def touched_by_pictures(
    screen: WidgetScreen, *, visible_bands: dict[str, tuple[VisibleBand, ...]]
) -> list[tuple[str, str]]:
    """
    :param screen: What the phone shows.
    :param visible_bands: Where each picture is visible, by its name.
    :return: Each text or button that a visible part of a picture meets, after the
        picture's name.
    """
    solid = (
        *screen.pieces_of(kind=PieceKind.TEXT),
        *screen.pieces_of(kind=PieceKind.PLATE),
    )
    return [
        (name, piece.text or piece.kind)
        for picture in screen.pieces_of(kind=PieceKind.PICTURE)
        for name in [Path(picture.address).stem]
        for piece in solid
        if piece.meets(other=picture)
        and any(
            piece.meets(other=picture.part(band=band)) for band in visible_bands[name]
        )
    ]


def test_no_picture_touches_a_text_or_a_button(
    sweep: list[SweptScreen], visible_bands: dict[str, tuple[VisibleBand, ...]]
):
    """
    Only the clear edge of a picture may lie over one.
    """
    wrong = [
        (str(swept), touched)
        for swept in sweep
        for touched in touched_by_pictures(swept.screen, visible_bands=visible_bands)
    ]

    assert wrong == []


@pytest.mark.parametrize("font_scale", [1, 1.15, 1.3, 1.5])
def test_nothing_the_robot_does_touches_a_text_or_a_button(
    phone: WidgetPhone,
    visible_bands: dict[str, tuple[VisibleBand, ...]],
    font_scale: float,
):
    """
    Its arms reach further in some scenes than in others, and the letters of its sleep
    furthest.
    """
    sides = ((338, 540), (350, 524), (326, 472), (300, 204), (250, 320), (700, 480))
    sizes = [
        *(size.value for size in UsualSize),
        *(WidgetSize(width=width, height=height) for width, height in sides),
    ]
    monday = datetime(2026, 5, 4, tzinfo=UTC)
    screens = phone.show(
        visits=[
            dataclasses.replace(
                WidgetVisit.showing(widget=widget, size=size),
                font_scale=font_scale,
                looked_at=monday + timedelta(days=day, hours=hour),
            )
            for widget, size, day, hour in product(
                files_of_every_shape().values(),
                sizes,
                range(6),
                (7, 10, 13, 16, 20, 23),
            )
            if hour == 20 or day < 2
        ]
    )

    assert {screen.scene for screen in screens} - {None} == {
        name for name in visible_bands if not name.startswith("chick-")
    }
    assert [
        (screen.scene, touched)
        for screen in screens
        for touched in touched_by_pictures(screen, visible_bands=visible_bands)
    ] == []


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
    Each text that counts the tasks is right, and one is there wherever it has room.
    """
    wrong = []
    for swept in sweep:
        opened = swept.screen.addresses_by_description
        tasks = tasks_by_description(swept.published)
        hidden = len(tasks.keys() - opened.keys())
        counts = hidden_task_counts(swept.screen, shown=len(tasks) - hidden)
        if hidden and not counts and not has_room_for_a_count(swept):
            continue
        if counts != ({hidden} if hidden else set()):
            wrong.append((str(swept), hidden, counts))

    assert wrong == []


def hidden_task_counts(screen: WidgetScreen, *, shown: int) -> set[int]:
    """
    :param screen: What the phone shows.
    :param shown: How many tasks have a button.
    :return: How many tasks without a button each text of the screen speaks of, such as
        ``Then Feed cat · 3 more``, ``4 more``, ``+4`` or ``All 5``.
    """
    counts = set()
    for text in screen.pieces_of(kind=PieceKind.TEXT):
        named = 1 if text.text.startswith("Then ") else 0
        *_, last = text.text.split(" · ")
        match last.split():
            case [number, "more"]:
                counts.add(named + int(number))
            case ["All", number]:
                counts.add(int(number) - shown)
            case [number] if number.startswith("+"):
                counts.add(int(number))
            case _ if named:
                counts.add(named)
    return counts


def has_room_for_a_count(swept: SweptScreen) -> bool:
    """
    :param swept: A look at a file with tasks.
    :return: Whether a count has room: beside the robot of a wide widget, as a line under
        two lines of the first task's title, or at least as ``+4`` beside the first task's
        button, which for that may be no longer than usual.
    """
    size, letters = swept.visit.size, swept.visit.font_scale
    controls = min(letters, 1.25)
    edge = 16 if size.width < 150 or size.height < 130 else 20
    title_top = edge + 30 * controls
    title_height = 2 * 14 * 1.25 * letters
    line_of_count = 3 + 12 * 1.25 * letters + 14
    if size.width >= 300 or size.height >= title_top + title_height + line_of_count:
        return True
    label = swept.published.tasks[0].actions[0].label
    button = min(bold_width(label) * 13 * letters * 1.1 + 26, 90 * letters)
    count = 1.5 * 13 * letters
    return size.width - 2 * edge - button - 8 >= count


def bold_width(text: str) -> float:
    """
    :param text: A text.
    :return: How wide it is in bold letters, as a multiple of their size.
    """
    widths = json.loads(TextFile(path=WidgetFile.LETTER_WIDTHS).read())["bold"]
    return sum(widths[letter] for letter in text) / 1000


def test_a_count_under_the_title_opens_all_tasks_where_a_finger_has_room(
    sweep: list[SweptScreen],
):
    """
    In the low widgets that have no button that says so.
    """
    opens_all, wrong = set(), []
    for swept in sweep:
        size, screen = swept.visit.size, swept.screen
        if size.width >= 300 or size.height >= 250 or "See all" in screen.words:
            continue
        others = [
            area
            for area in screen.pieces_of(kind=PieceKind.AREA)
            if area.description != "See all"
        ]
        under_title = [
            text
            for text in screen.pieces_of(kind=PieceKind.TEXT)
            if text.text.endswith(" more") and not text.meets(other=others[0])
        ]
        for text in under_title:
            has_room = size.height - 8 - others[0].foot >= 32
            opens_all.add(has_room)
            if (text.text in screen.words_in(description="See all")) != has_room:
                wrong.append((str(swept), text.text))

    assert opens_all == {True, False}
    assert wrong == []


@pytest.mark.parametrize("height", [130, 180, 249])
def test_from_300_wide_on_the_words_stand_beside_the_robot(
    phone: WidgetPhone, published: PhoneWidget, height: int
):
    """
    A narrower low widget has no room for the logo, as its title takes the whole width.
    """
    narrow, wide = phone.show(
        visits=[
            WidgetVisit.showing(
                widget=published, size=WidgetSize(width=width, height=height)
            )
            for width in (299, 300)
        ]
    )

    logo = "basstler, all tasks"
    assert logo not in narrow.addresses_by_description
    assert logo in wide.addresses_by_description
    [first, *_] = narrow.pieces_of(kind=PieceKind.AREA)
    assert first.width == 299 - 2 * 8


@pytest.mark.parametrize("width", [250, 320, 360])
def test_a_long_button_leaves_the_robot_its_place(phone: WidgetPhone, width: int):
    """
    Its label ends early instead.
    """
    widget = files_of_every_shape()["a long button"]
    [button] = widget.tasks[0].actions
    [screen] = phone.show(
        visits=[
            WidgetVisit.showing(widget=widget, size=WidgetSize(width=width, height=320))
        ]
    )

    [label, *_] = [
        text.text.removesuffix("…")
        for text in screen.pieces_of(kind=PieceKind.TEXT)
        if text.text.startswith("Resume the")
    ]
    assert screen.scene is not None
    assert button.label.startswith(label)
    assert button.label != label


@pytest.mark.parametrize(
    "size", [WidgetSize(width=179, height=204), WidgetSize(width=214, height=150)]
)
def test_old_tasks_are_counted_too(
    phone: WidgetPhone, published: PhoneWidget, size: WidgetSize
):
    """
    Their age does not take the place of the count.
    """
    [screen] = phone.show(
        visits=[
            WidgetVisit.showing(
                widget=published,
                size=size,
                looked_at=published.built_at + timedelta(days=4),
            )
        ]
    )

    assert {"4 days old", "4 d old"} & says(screen)
    assert hidden_task_counts(screen, shown=1) == {len(published.tasks) - 1}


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
        pytest.param(WidgetSize(width=249, height=204), id="narrow"),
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
    ("width", "font_scale", "least_height"),
    [
        (337, 1, 310),
        (337, 1.15, 330),
        (337, 1.3, 350),
        (337, 1.5, 400),
        (179, 1, 360),
        (179, 1.15, 390),
        (179, 1.3, 420),
        (179, 1.5, 430),
    ],
)
def test_four_tasks_have_a_button_from_this_height_on(
    phone: WidgetPhone,
    published: PhoneWidget,
    width: int,
    font_scale: float,
    least_height: int,
):
    """
    Their titles are long, so this is the hardest case; larger letters need more height.
    """
    usual = WidgetVisit.showing(widget=published)
    heights = (least_height - 10, *range(least_height, 701, 10))
    below, *from_there_on = phone.show(
        visits=[
            dataclasses.replace(
                usual,
                size=WidgetSize(width=width, height=height),
                font_scale=font_scale,
            )
            for height in heights
        ]
    )

    first_four = set(list(tasks_by_description(published))[:4])
    assert not first_four <= below.addresses_by_description.keys()
    assert all(
        first_four <= screen.addresses_by_description.keys() for screen in from_there_on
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


@pytest.mark.parametrize("days", [3, 15, 120])
def test_old_tasks_say_how_old_they_are(
    phone: WidgetPhone, published: PhoneWidget, days: int
):
    """
    From the third day on none of them is for now, and the age stands beside them where
    a small widget's letters are not too large for it.
    """
    sizes = [
        *(size.value for size in UsualSize),
        *(
            WidgetSize(width=width, height=height)
            for width, height in product(
                (179, 250, 300, 374, 440), (180, 204, 250, 350, 419)
            )
        ),
    ]
    looks = [
        dataclasses.replace(
            WidgetVisit.showing(
                widget=published,
                size=size,
                looked_at=published.built_at + timedelta(days=days, hours=1),
            ),
            font_scale=font_scale,
        )
        for size, font_scale in product(sizes, (1, 1.15, 1.3, 1.5))
    ]

    wrong = [
        (look.size, look.font_scale, screen.words)
        for look, screen in zip(looks, phone.show(visits=looks), strict=True)
        if "Now" in screen.words.split()
        or (
            (
                look.size.width >= 250
                or look.size.height >= 280
                or look.font_scale <= 1.15
            )
            and not {f"{days} days old", f"{days} d old"} & says(screen)
        )
    ]
    assert wrong == []


def says(screen: WidgetScreen) -> set[str]:
    """
    :param screen: What the phone shows.
    :return: Each single thing its texts say, which stand between dots.
    """
    return {
        part
        for text in screen.pieces_of(kind=PieceKind.TEXT)
        for part in text.text.split(" · ")
    }


@pytest.mark.parametrize("size", UsualSize)
def test_tasks_of_the_weekend_are_not_old_yet(
    phone: WidgetPhone, published: PhoneWidget, size: UsualSize
):
    """
    Two days may pass without a word about it.
    """
    [screen] = phone.show(
        visits=[
            WidgetVisit.showing(
                widget=published,
                size=size.value,
                looked_at=published.built_at + timedelta(days=2),
            )
        ]
    )

    assert "old" not in screen.words.split()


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


@pytest.mark.parametrize(
    ("time_zone", "ahead_of_utc", "scenes", "hours"),
    [
        ("UTC", timedelta(), {"review", "code"}, [12, 15, 19, 22, 6, 9]),
        (
            "Asia/Tokyo",
            timedelta(hours=9),
            {"knitting", "write", "think"},
            [22, 6, 9, 12, 15, 19],
        ),
    ],
)
def test_the_robot_lives_by_the_clock_of_the_phone(
    phone: WidgetPhone,
    published: PhoneWidget,
    time_zone: str,
    ahead_of_utc: timedelta,
    scenes: set[str],
    hours: list[int],
):
    """
    At ten in the morning in UTC it is evening in Tokyo, and the robot next does
    something else at the hours of that place.
    """
    look = dataclasses.replace(
        WidgetVisit.showing(widget=published), time_zone=time_zone
    )
    [screen] = phone.show(visits=[look])

    assert screen.scene in scenes
    assert [(change + ahead_of_utc).hour for change in screen.changes] == hours


def test_every_picture_shown_exists_and_every_picture_is_shown(
    phone: WidgetPhone, published: PhoneWidget
):
    """
    Every palette has each picture the widget asks for within a week, and no other.
    """
    start = datetime(2026, 5, 4, tzinfo=UTC)
    screens = phone.show(
        visits=[
            WidgetVisit(
                replies=(SiteReply.publishing(widget=published),),
                looked_at=start + timedelta(hours=hours),
                settings=WidgetSettings(colours=colours),
            )
            for colours in every_palette()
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


# %% the colours


def every_palette() -> list[str]:
    """
    :return: The titles of the palettes, each of which has a directory of pictures.
    """
    return [
        path.name.replace("-", " ").capitalize()
        for path in WidgetFile.PICTURES.iterdir()
        if path.is_dir()
    ]


@pytest.mark.parametrize("colours", every_palette())
@pytest.mark.parametrize("size", UsualSize)
def test_every_text_stands_out_from_what_is_under_it(
    phone: WidgetPhone, published: PhoneWidget, colours: str, size: UsualSize
):
    """
    By day and by night, by at least the ratio that small letters need.
    """
    look = dataclasses.replace(
        WidgetVisit.showing(widget=published, size=size.value),
        settings=WidgetSettings(colours=colours),
    )
    [screen] = phone.show(visits=[look])

    too_faint = [
        (text.text, paint, ratio)
        for text in screen.pieces_of(kind=PieceKind.TEXT)
        for paint in paints_under(text, screen=screen)
        if (ratio := text.paints[0].least_contrast(other=paint)) < 4.5
    ]
    assert too_faint == []


def paints_under(text: ScreenPiece, *, screen: WidgetScreen) -> tuple[Paint, ...]:
    """
    :param text: A text of the screen.
    :param screen: What the phone shows.
    :return: The colour of the button, the sun or the speech the text stands in, else
        every colour of the garden.
    """
    [ground] = screen.pieces_of(kind=PieceKind.GROUND)
    forms = [
        piece
        for kind in (PieceKind.PLATE, PieceKind.DRAWING)
        for piece in screen.pieces_of(kind=kind)
    ]
    around = [
        form.paints[:1]
        for form in forms
        if form.width < ground.width and text.is_within(other=form)
    ]
    return around[0] if around else ground.paints


@pytest.mark.parametrize("colours", every_palette())
def test_the_sky_is_darker_by_night(
    phone: WidgetPhone, published: PhoneWidget, colours: str
):
    """
    Unless its user wants it always light or always dark.
    """
    usual = WidgetVisit.showing(widget=published)
    following, light, dark = (
        screen.pieces_of(kind=PieceKind.GROUND)[0].paints
        for screen in phone.show(
            visits=[
                dataclasses.replace(
                    usual, settings=WidgetSettings(colours=colours, light=light)
                )
                for light in ("Follow the phone", "Always light", "Always dark")
            ]
        )
    )

    sky, *_ = following
    assert relative_luminance(sky.night) < relative_luminance(sky.day)
    assert light == tuple(Paint(day=one.day, night=one.day) for one in following)
    assert dark == tuple(Paint(day=one.night, night=one.night) for one in following)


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
