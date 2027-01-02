"""
A phone the tests show the widget on: the visits it makes, and what its screen then holds.
"""

from __future__ import annotations

import json
from base64 import b64encode
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum, StrEnum
from itertools import batched
from pathlib import Path
from typing import Annotated, Self

from playwright.sync_api import Page
from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.plan_site.phone_widget import PhoneWidget
from basstler.text_file import TextFile

from basstler_testing.constants.paths import RepositoryLocation

from .browser_script import BrowserScript

# %% the files


class WidgetFile(PathEnumeration):
    """
    The files of the phone widget, and those its tests read.
    """

    DIRECTORY = RepositoryLocation.PLUGIN / "skills" / "phone-widget" / "widget"
    """
    What is published as the widget.
    """

    PROGRAM = DIRECTORY / "widget.js"
    """
    The widget's code.
    """

    MANIFEST = DIRECTORY / "widget.json"
    """
    What the phone may let the widget do.
    """

    PICTURES = RepositoryLocation.ROOT / "assets" / "phone-widget"
    """
    The pictures the widget shows, one directory per palette.
    """

    SAMPLE = Path(__file__).with_name("phone_widget_sample.json")
    """
    An invented file as the site publishes it.
    """

    LETTER_WIDTHS = Path(__file__).with_name("phone_letter_widths.json")
    """
    The widths of Roboto's letters, in thousandths of their size.
    """


# %% where a picture is visible


class VisibleBand(ValidatedJSONModel):
    """
    The visible part of one band of a picture, in shares of the picture's sides.
    """

    left: float
    """
    Where it begins.
    """

    top: float
    """
    Where the band begins.
    """

    width: float
    """
    How wide it is.
    """

    height: float
    """
    How high the band is.
    """


# %% how large the widget is


@dataclass(frozen=True, kw_only=True)
class WidgetSize:
    """
    The room a widget has, in the phone's units.
    """

    width: int
    """
    How wide it is.
    """

    height: int
    """
    How high it is.
    """


class UsualSize(Enum):
    """
    The sizes the widget is most often placed at.
    """

    LARGE = WidgetSize(width=337, height=584)
    """
    The whole width and most of the height.
    """

    HALF = WidgetSize(width=337, height=376)
    """
    The whole width and half the height.
    """

    WIDE = WidgetSize(width=337, height=180)
    """
    The whole width, low.
    """

    TALL = WidgetSize(width=179, height=419)
    """
    Half the width, high.
    """

    SMALL = WidgetSize(width=179, height=204)
    """
    Half the width, low.
    """


# %% what the phone does


class SiteReply(ValidatedJSONModel):
    """
    What the phone gets when it asks for the site's file.
    """

    text: str = ""
    """
    The body.
    """

    status: int = 200
    """
    The HTTP status, or 0 where there is no network.
    """

    @classmethod
    def publishing(cls, *, widget: PhoneWidget) -> Self:
        """
        :param widget: The file the site publishes.
        :return: The reply holding it.
        """
        return cls(text=json.dumps(widget.to_json()))


class WidgetSettings(ValidatedJSONModel):
    """
    What the phone's user chose for the widget.
    """

    colours: str
    """
    The palette's title.
    """

    light: str = "Follow the phone"
    """
    Whether the widget is light or dark.
    """


class WidgetVisit(ValidatedJSONModel):
    """
    One look at the widget, after the loads before it.
    """

    replies: tuple[SiteReply, ...] = ()
    """
    What each load got, the last one right before the look.
    """

    size: WidgetSize = UsualSize.LARGE.value
    """
    The room the widget has.
    """

    font_scale: Annotated[float, Field(alias="fontScale")] = 1
    """
    How much larger than usual the phone's user reads.
    """

    looked_at: Annotated[datetime, Field(alias="lookedAt")] = datetime(
        2026, 5, 4, 10, tzinfo=UTC
    )
    """
    When the look is.
    """

    time_zone: Annotated[str, Field(alias="timeZone")] = "UTC"
    """
    The name of the time zone the phone is in.
    """

    settings: WidgetSettings | None = None
    """
    The choices, ``None`` on a phone that has no settings yet.
    """

    @classmethod
    def showing(
        cls,
        *,
        widget: PhoneWidget,
        size: WidgetSize = UsualSize.LARGE.value,
        looked_at: datetime | None = None,
    ) -> Self:
        """
        :param widget: The file the site publishes.
        :param size: The room the widget has.
        :param looked_at: When the look is, or ``None`` for the morning after
            the sample's file was built.
        :return: A look after the first load of that file.
        """
        usual = cls(replies=(SiteReply.publishing(widget=widget),), size=size)
        return replace(usual, looked_at=looked_at) if looked_at else usual


# %% what the screen holds


class Paint(ValidatedJSONModel):
    """
    A colour the widget paints with, by day and by night.
    """

    day: str
    """
    The colour on a light phone, such as ``#1F6974``.
    """

    night: str
    """
    The colour on a dark phone.
    """

    def least_contrast(self, *, other: Paint) -> float:
        """
        :param other: The colour beside or under this one.
        :return: The ratio by which the two differ, 1 for the same colour, by day or by
            night, whichever is less.
        """
        return min(
            contrast(self.day, other.day),
            contrast(self.night, other.night),
        )


def contrast(one: str, other: str) -> float:
    """
    :param one: A colour.
    :param other: Another colour.
    :return: The contrast ratio as the accessibility guidelines for the web define it.
    """
    darker, lighter = sorted(map(relative_luminance, (one, other)))
    return (lighter + 0.05) / (darker + 0.05)


def relative_luminance(colour: str) -> float:
    """
    :param colour: A colour such as ``#1F6974``.
    :return: How light it is, from 0 for black to 1 for white.
    """
    parts = [channel / 255 for channel in bytes.fromhex(colour.removeprefix("#"))]
    red, green, blue = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
        for part in parts
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


class PieceKind(StrEnum):
    """
    What a piece of the screen is.
    """

    GROUND = "ground"
    """
    The widget's background, from edge to edge.
    """

    TEXT = "text"
    """
    One line of text, as large as its letters.
    """

    PLATE = "plate"
    """
    The ground of a button.
    """

    AREA = "area"
    """
    Where a tap opens an address.
    """

    DRAWING = "drawing"
    """
    Drawn forms.
    """

    PICTURE = "picture"
    """
    A downloaded picture.
    """


class ScreenPiece(ValidatedJSONModel):
    """
    One thing on the screen and its place.
    """

    kind: PieceKind
    """
    What it is.
    """

    left: float
    """
    The distance from the widget's left edge.
    """

    top: float
    """
    The distance from the widget's upper edge.
    """

    width: float
    """
    The piece's width.
    """

    height: float
    """
    The piece's height.
    """

    text: str
    """
    The words of a text.
    """

    address: str
    """
    What a tap opens, or where a picture is from.
    """

    description: str
    """
    What a screen reader says of a tap area.
    """

    holder: int | None
    """
    The position of the tap area the piece stands in, among the screen's pieces.
    """

    is_cut: Annotated[bool, Field(alias="isCut")]
    """
    Whether a text has less room than its letters need.
    """

    paints: tuple[Paint, ...]
    """
    The colours it is painted with.
    """

    @property
    def right(self) -> float:
        """
        The distance of the right end from the widget's left edge.
        """
        return self.left + self.width

    @property
    def foot(self) -> float:
        """
        The distance of the lower end from the widget's upper edge.
        """
        return self.top + self.height

    def part(self, *, band: VisibleBand) -> Self:
        """
        :param band: A part of a picture.
        :return: That part of this piece.
        """
        return replace(
            self,
            left=self.left + band.left * self.width,
            top=self.top + band.top * self.height,
            width=band.width * self.width,
            height=band.height * self.height,
        )

    def is_within(self, *, other: ScreenPiece) -> bool:
        """
        :param other: Another piece of the screen.
        :return: Whether all of this one lies in it.
        """
        return (
            other.left <= self.left
            and other.top <= self.top
            and self.right <= other.right
            and self.foot <= other.foot
        )

    def meets(self, *, other: ScreenPiece) -> bool:
        """
        :param other: Another piece of the screen.
        :return: Whether both share more than an edge, by half a unit.
        """
        across = min(self.right, other.right) - max(self.left, other.left)
        down = min(self.foot, other.foot) - max(self.top, other.top)
        return min(across, down) > 0.5


class WidgetScreen(ValidatedJSONModel):
    """
    What the phone shows after a visit's loads.
    """

    pieces: tuple[ScreenPiece, ...]
    """
    Everything on the home screen's widget, in the order it is painted.
    """

    asked: tuple[str, ...]
    """
    The addresses the loads asked for.
    """

    failures: int
    """
    How many loads failed.
    """

    changes: tuple[datetime, ...]
    """
    When the widget next changes on its own.
    """

    circle: tuple[str, ...]
    """
    The texts of the round widget on the lock screen.
    """

    rectangle: tuple[str, ...]
    """
    The texts of the wide widget on the lock screen.
    """

    def pieces_of(self, *, kind: PieceKind) -> tuple[ScreenPiece, ...]:
        """
        :param kind: What to look for.
        :return: The pieces of that kind.
        """
        return tuple(piece for piece in self.pieces if piece.kind is kind)

    @property
    def words(self) -> str:
        """
        Every text of the widget, line after line from the top.
        """
        texts = sorted(
            self.pieces_of(kind=PieceKind.TEXT),
            key=lambda piece: (round(piece.top), piece.left),
        )
        return " ".join(piece.text for piece in texts)

    def words_in(self, *, description: str) -> str:
        """
        :param description: What a screen reader says of a tap area.
        :return: The texts the area holds, in the order they are painted.
        """
        return " ".join(
            piece.text
            for piece in self.pieces_of(kind=PieceKind.TEXT)
            if piece.holder is not None
            and self.pieces[piece.holder].description == description
        )

    @property
    def addresses_by_description(self) -> dict[str, str]:
        """
        What each tap area opens, by what a screen reader says of it.
        """
        return {
            area.description: area.address
            for area in self.pieces_of(kind=PieceKind.AREA)
        }

    @property
    def scene(self) -> str | None:
        """
        What the robot does, or ``None`` where it has no room.
        """
        scenes = [
            Path(picture.address).stem
            for picture in self.pieces_of(kind=PieceKind.PICTURE)
        ]
        return next((name for name in scenes if not name.startswith("chick-")), None)


# %% the phone


@dataclass(frozen=True, kw_only=True)
class WidgetPhone:
    """
    Runs the widget in a browser page, as the phone's own engine is not at hand.
    """

    page: Page
    """
    The page it runs in.
    """

    program: str = field(
        default_factory=lambda: TextFile(path=WidgetFile.PROGRAM).read()
    )
    """
    The widget's code.
    """

    visits_at_once: int = 500
    """
    How many looks the page makes in one go; it runs out of memory with many thousands.
    """

    def show(self, *, visits: Sequence[WidgetVisit]) -> list[WidgetScreen]:
        """
        :param visits: The looks at the widget, each on a phone of its own.
        :return: What each of them shows.
        """
        host = TextFile(path=BrowserScript.PHONE_WIDGET_HOST).read()
        letter_widths = TextFile(path=WidgetFile.LETTER_WIDTHS).read()
        answers = [
            self.page.evaluate(
                host,
                {
                    "program": self.program,
                    "letterWidths": json.loads(letter_widths),
                    "visits": [visit.to_json() for visit in some_visits],
                },
            )
            for some_visits in batched(visits, self.visits_at_once)
        ]
        return [
            WidgetScreen.from_json(data=screen)
            for answer in answers
            for screen in json.loads(answer)
        ]

    def visible_bands(self, *, picture: Path) -> tuple[VisibleBand, ...]:
        """
        :param picture: A PNG file.
        :return: Where it is visible, from its top to its foot.
        """
        content = b64encode(picture.read_bytes()).decode("ascii")
        bands = self.page.evaluate(
            TextFile(path=BrowserScript.VISIBLE_BANDS).read(),
            {"address": f"data:image/png;base64,{content}", "bands": 30},
        )
        return tuple(VisibleBand.from_json(data=band) for band in bands)
