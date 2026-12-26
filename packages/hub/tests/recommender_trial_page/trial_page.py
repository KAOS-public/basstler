"""
The trial page as its tests open it: a reader's devices, their tabs and what the page's
controls are called.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from typing import Any

from basstler_testing.browser_fixtures import PAGE_TIMEOUT_MILLISECONDS
from basstler_testing.constants.paths import BrowserScript
from playwright.sync_api import BrowserContext, Error, Locator, Page, ViewportSize

from basstler.recommender.locations import RecommenderPageFile
from basstler.text_file import TextFile

from .fake_database import TEST_FILES, Availability, Collection, FakeDatabase

# %% fixed words


class Viewport(Enum):
    """
    The screens the page is shown on.
    """

    PHONE = ViewportSize(width=360, height=740)
    """
    A narrow phone.
    """

    SMALL_PHONE = ViewportSize(width=320, height=568)
    """
    The narrowest phone still in use.
    """

    USUAL_PHONE = ViewportSize(width=390, height=844)
    """
    A phone of today's usual size.
    """

    DESKTOP = ViewportSize(width=1280, height=900)
    """
    A desktop's window.
    """


class ColorScheme(StrEnum):
    """
    The viewer's theme.
    """

    LIGHT = "light"
    """
    Dark text on a light ground.
    """

    DARK = "dark"
    """
    Light text on a dark ground.
    """


class ButtonName(StrEnum):
    """
    What the page's buttons say.
    """

    NEEDED = "I needed this today"
    """
    The entry was needed.
    """

    NOT_NOW = "Not now"
    """
    The entry is put off.
    """

    WRONG_PLACE = "Wrong place in the list"
    """
    The entry stands too high or too low.
    """

    DONE = "I did it"
    """
    The entry is finished.
    """

    UNDO = "Undo"
    """
    Take back a saved answer.
    """

    ADD_MORE = "Add more"
    """
    Show the questions waiting behind the first.
    """

    NEW_LIST = "A new list is ready. Show it"
    """
    Replace the shown list by the newest.
    """

    TRY_AGAIN = "Try again"
    """
    Send the changes that failed once more.
    """

    DISCARD = "Discard"
    """
    Give up the changes that failed.
    """

    WOULD_HAVE_HELPED = "It would have helped"
    """
    The need was there and work went on without it.
    """

    WAS_THERE = "I used it because it was there"
    """
    There was no need.
    """

    LEFT = "This one"
    """
    The comparison's left side is chosen.
    """

    RIGHT = "That one"
    """
    The comparison's right side is chosen.
    """

    CANNOT_TELL = "I cannot tell"
    """
    The comparison has no answer.
    """

    UNDO_COMPARISON = "Undo the last answer"
    """
    Ask the last comparison again.
    """


class PagePart(StrEnum):
    """
    What the buttons for the page's parts say, of which one part is shown at a time.
    """

    TODAY = "Today"
    """
    The list, the questions, this week's shares, the form for a need and the
    comparisons.
    """

    WEEKS = "Weeks"
    """
    The picture of the coming weeks.
    """

    YOU = "You"
    """
    What was needed, the finding of the week, the preferences and the settings.
    """


class PageScript(Enum):
    """
    The scripts the tests run in the page, each a function in a file of its own.
    """

    DELIVER_CHANGES = TEST_FILES / "deliver_fake_database.js"
    """
    Tell the page's listeners what the database holds now.
    """

    HIDE = TEST_FILES / "hide_the_page.js"
    """
    Make the page believe the reader went to another application.
    """

    UNFOLD_EVERYTHING = TEST_FILES / "unfold_everything.js"
    """
    Open every folded part.
    """

    KEPT_TEXT = TEST_FILES / "kept_unsent_text.js"
    """
    Tell what the browser keeps of the unsaved text.
    """

    KEEP_TEXT = TEST_FILES / "keep_unsent_text.js"
    """
    Let the browser keep the given unsaved text.
    """

    SCROLL_TO_HEIGHT = TEST_FILES / "scroll_middle_to_height.js"
    """
    Scroll until an element's middle is at the given height of the screen.
    """

    FILLED_STEPS = TEST_FILES / "filled_steps_of_each_help.js"
    """
    Count the filled steps of each scale.
    """

    TARGETS_TOO_SMALL = TEST_FILES / "targets_too_small_to_tap.js"
    """
    Name the controls a finger would miss.
    """

    TEXTS_HARD_TO_READ = TEST_FILES / "texts_hard_to_read.js"
    """
    Name the texts with too little contrast.
    """

    LETTERS_NOT_ENLARGED = TEST_FILES / "letters_not_enlarged.js"
    """
    Name the texts whose letters are smaller than twice the smallest the page uses,
    without the numbers in the bars, which the words beside them repeat.
    """

    CUT_OFF_TEXTS = TEST_FILES / "texts_cut_off.js"
    """
    Name the texts that are wider than the box they are in.
    """

    LINE_COUNT = TEST_FILES / "line_count.js"
    """
    Count the lines an element's text takes.
    """

    LETTER_HEIGHT = TEST_FILES / "letter_height.js"
    """
    Tell how large an element's letters are, in pixels.
    """

    LETTER_COLOR = TEST_FILES / "letter_color.js"
    """
    Tell the colour of an element's letters.
    """

    METER_PARTS = TEST_FILES / "meter_parts.js"
    """
    Tell where each part of a share's bar ends, in percent of the bar.
    """

    SCREEN_COUNT = TEST_FILES / "screen_count.js"
    """
    Tell how many screens high the page is.
    """

    LOOK_AGAIN = TEST_FILES / "look_at_the_page_again.js"
    """
    Make the page believe the reader came back to it.
    """

    FITS_ITS_WIDTH = BrowserScript.PAGE_FITS_ITS_WIDTH.value
    """
    Tell whether the page needs no sideways scrolling.
    """

    @property
    def source(self) -> str:
        """
        The script's text.
        """
        return TextFile(path=self.value).read()


SECOND_TAP_MILLISECONDS = 500
"""
A pause after which the page takes a tap for a new one.
"""

POLL_MILLISECONDS = 20
"""
A pause between two looks at the database, in which the page's script can run.
"""

CLOSED = (
    "#part-today :is(.opener[aria-expanded=false], .part:not([open]) > summary):visible"
)
"""
What opens a closed entry or a folded part of today.
"""


# %% the reader's devices


@dataclass(frozen=True, kw_only=True)
class Spot:
    """
    A place on the screen a finger aims at.
    """

    left: float
    """
    The distance from the screen's left edge, in pixels.
    """

    top: float
    """
    The distance from the screen's upper edge, in pixels.
    """


@dataclass(kw_only=True)
class TrialPage:
    """
    The trial page in one tab of a device.
    """

    page: Page
    """
    The browser's page.
    """

    device: Device
    """
    The device it is open on.
    """

    @property
    def database(self) -> FakeDatabase:
        """
        The documents behind the page.
        """
        return self.device.database

    def load(
        self,
        *,
        viewport: Viewport = Viewport.PHONE,
        color_scheme: ColorScheme = ColorScheme.LIGHT,
    ) -> TrialPage:
        """
        :param viewport: The screen the page is shown on.
        :param color_scheme: The viewer's theme.
        :return: This page, loaded and past the moment in which it ignores taps.
        """
        self.page.set_viewport_size(viewport.value)
        self.page.emulate_media(color_scheme=color_scheme)
        self.page.clock.install()
        with self.waiting_for_documents():
            self.page.goto(RecommenderPageFile.TRIAL.as_uri())
        return self

    def load_unfolded(self, *, viewport: Viewport = Viewport.PHONE) -> TrialPage:
        """
        :param viewport: The screen the page is shown on.
        :return: This page, loaded, with every entry and every part of today open.
        """
        self.load(viewport=viewport)
        self.unfold()
        return self

    def reload_unfolded(self) -> None:
        """
        Load the page again and open every entry and every part of today.
        """
        self.reload()
        self.unfold()

    def unfold(self) -> None:
        """
        Open every entry and every part of today, as a reader taps them open.
        """
        closed = self.page.locator(CLOSED)
        while closed.count():
            closed.first.click()
            self.wait_out_second_tap()

    def open_part_of_today(self, *, title: str) -> None:
        """
        Tap the line that a folded part of today is.

        :param title: What the line says.
        """
        self.wait_out_second_tap()
        self.page.locator(".part > summary").filter(has_text=title).click()
        self.wait_out_second_tap()

    def reload(self) -> None:
        """
        Load the page again, past the moment in which it ignores taps.
        """
        with self.waiting_for_documents():
            self.page.reload()

    @contextmanager
    def waiting_for_documents(self) -> Iterator[None]:
        """
        Do what loads the page, then wait until the database has answered every
        listener.
        """
        read_count = self.database.read_count
        yield
        if self.database.availability == Availability.OPEN:
            self.wait_until(
                condition=lambda: (
                    self.database.read_count >= read_count + len(Collection)
                )
            )
        self.wait_out_second_tap()

    def wait_for_writes(self, *, count: int) -> None:
        """
        Wait until the database has answered *count* writes since the test began.
        """
        self.wait_until(condition=lambda: self.database.finished_write_count >= count)

    def try_again(self) -> None:
        """
        Send the one failed change again and wait for the answer.
        """
        count = self.database.finished_write_count + 1
        self.tap(name=ButtonName.TRY_AGAIN)
        self.wait_for_writes(count=count)

    def wait_until(self, *, condition: Callable[[], bool]) -> None:
        """
        Let the page run until *condition* holds, or fail.
        """
        for _ in range(PAGE_TIMEOUT_MILLISECONDS // POLL_MILLISECONDS):
            if condition():
                return
            self.page.wait_for_timeout(POLL_MILLISECONDS)
        assert condition()

    def wait_out_second_tap(self) -> None:
        """
        Let the page's clock pass the moment in which it takes a tap for a second one.
        """
        self.page.wait_for_timeout(POLL_MILLISECONDS)
        self.pass_time(milliseconds=SECOND_TAP_MILLISECONDS)

    def pass_time(self, *, milliseconds: int) -> None:
        """
        Put the page's clock forward.
        """
        self.page.clock.fast_forward(milliseconds)

    def run(self, *, script: PageScript) -> Any:
        """
        :return: What *script* answers in the page.
        """
        return self.page.evaluate(script.source)

    def deliver_changes(self) -> None:
        """
        Send the page the documents as the database holds them now.
        """
        self.run(script=PageScript.DELIVER_CHANGES)

    def button(self, *, name: ButtonName) -> Locator:
        """
        :return: The first visible button on the page called *name*.
        """
        return self.page.get_by_role("button", name=name, exact=True).first

    def tap(self, *, name: ButtonName) -> None:
        """
        Tap the first button called *name*, past the moment in which taps are ignored.
        """
        self.wait_out_second_tap()
        self.button(name=name).click()

    def open_part(self, *, part: PagePart) -> None:
        """
        Show one part of the page, past the moment in which taps are ignored.
        """
        self.wait_out_second_tap()
        self.page.locator("nav").get_by_role("button", name=part, exact=True).click()
        self.wait_out_second_tap()

    def section(self, *, name: str) -> Locator:
        """
        :param name: The section's heading.
        :return: The section, once it is shown.
        """
        return self.page.get_by_role("region", name=name, exact=True)

    def field(self, *, label: str) -> Locator:
        """
        :return: The first field on the page labelled *label*.
        """
        return self.page.get_by_label(label, exact=True).first

    def spot_of(self, *, control: Locator) -> Spot:
        """
        :return: Where on the screen the middle of *control* is now.
        """
        box = control.bounding_box()
        assert box
        return Spot(left=box["x"] + box["width"] / 2, top=box["y"] + box["height"] / 2)

    def tap_spot(self, *, spot: Spot) -> None:
        """
        Tap a place on the screen, whatever is there by now.
        """
        self.page.mouse.click(spot.left, spot.top)

    def titles(self) -> Locator:
        """
        :return: The titles of the list's entries.
        """
        return self.page.locator("#recommendations h2")

    def unsaved_bar(self) -> Locator:
        """
        :return: The bar naming what is not saved.
        """
        return self.page.locator("#unsaved")

    def comparison_progress(self) -> Locator:
        """
        :return: The line telling which comparison is asked.
        """
        return self.page.locator("#pair-progress")


@dataclass(kw_only=True)
class Device:
    """
    A reader's device: a browser whose tabs share what they store.
    """

    context: BrowserContext
    """
    The browser's session.
    """

    database: FakeDatabase
    """
    The documents behind every page opened on it.
    """

    errors: list[Error] = field(default_factory=list)
    """
    The errors the pages' scripts raised and did not handle.
    """

    carried_state: dict[str, Any] = field(default_factory=dict)
    """
    What the viewer carries over a reload for the page, once it does so.
    """

    def __post_init__(self) -> None:
        expose = self.context.expose_function
        expose("readFakeCollection", lambda name: self.database.read(name))
        expose("readFakeDocument", lambda path: self.database.read_document(path))
        expose("leaseFakeDocument", lambda *lease: self.database.lease(*lease))
        expose("startFakeWrite", lambda path: self.database.start_write(path))
        expose("areFakeWritesHeld", lambda: self.database.holds_writes)
        expose("areFakeReadsHeld", lambda: self.database.holds_reads)
        expose("finishFakeWrite", lambda *write: self.database.finish_write(*write))
        expose("fakeDatabaseAvailability", lambda: self.database.availability)
        self.context.on("weberror", lambda raised: self.errors.append(raised.error))
        self.context.add_init_script(path=TEST_FILES / "fake_database.js")

    def new_tab(self) -> TrialPage:
        """
        :return: The trial page in a new tab, not yet loaded.
        """
        return TrialPage(page=self.context.new_page(), device=self)

    def let_viewer_carry_state(self) -> None:
        """
        Let every page loaded from now on have its state carried over a reload by the
        viewer, in a browser that keeps nothing for it.
        """
        self.context.expose_function("carryState", self.carry_state)
        self.context.expose_function("readCarriedState", lambda: self.carried_state)
        self.context.add_init_script(path=TEST_FILES / "fake_hot_reload.js")

    def carry_state(self, state: dict[str, Any]) -> None:
        """
        :param state: What the page wants back after a reload.
        """
        self.carried_state = state
