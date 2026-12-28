"""
Tests for the page that shows the command its own address holds, opened in the browser.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest
from playwright.sync_api import Locator, Page, expect

from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.copy_page import CopyPage, CopyPageAttribute
from basstler.text_file import TextFile
from basstler_testing.constants.site import SiteSampleText

from .browser_script import BrowserScript
from .plan_page_builders import SampleSiteAssets

# %% opening the page


@pytest.fixture
def copy_page_url(browser_page: Page, tmp_path: Path) -> str:
    """
    The address of a copy page on disk, the browser's clipboard being recorded.
    """
    page_file = tmp_path / SiteFile.PAGE
    TextFile(path=page_file).write(
        text=CopyPage(
            site_assets=SampleSiteAssets.BESIDE_THE_PAGE.value,
            hub_url=SiteSampleText.SITE_URL,
        ).render()
    )
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    return page_file.as_uri()


def part(*, page: Page, attribute: CopyPageAttribute) -> Locator:
    """
    :return: The part of the copy page *attribute* marks.
    """
    return page.locator(f"[{attribute}]")


# %% a command in the address


@pytest.mark.parametrize(
    "command",
    [
        "/basstler:plan-item-kickoff my-plan my-item",
        "/plan-item-kickoff größe a#b?c&d=100%",
        "<img src=x onerror=alert(1)>",
        "/plan-create my-plan\nin two lines 🌱",
        "  spaces around it ",
    ],
)
def test_the_button_copies_exactly_the_command_the_address_holds(
    browser_page: Page, copy_page_url: str, command: str
):
    """
    The command is shown and copied as plain text, whatever characters it holds.
    """
    browser_page.goto(f"{copy_page_url}#{quote(command, safe='')}")

    shown = part(page=browser_page, attribute=CopyPageAttribute.COMMAND)
    assert shown.text_content() == command
    part(page=browser_page, attribute=CopyPageAttribute.COPY_BUTTON).click()
    assert browser_page.evaluate("window.copiedTexts") == [command]


def test_opening_another_command_in_the_same_tab_starts_afresh(
    browser_page: Page, copy_page_url: str
):
    """
    The command opened second is shown, beside a button that does not say it is copied.
    """
    browser_page.goto(f"{copy_page_url}#first")
    button = part(page=browser_page, attribute=CopyPageAttribute.COPY_BUTTON)
    label = button.text_content()
    button.click()
    expect(button).not_to_have_text(label)

    browser_page.goto(f"{copy_page_url}#second")

    expect(part(page=browser_page, attribute=CopyPageAttribute.COMMAND)).to_have_text(
        "second"
    )
    assert button.text_content() == label


def test_another_command_is_shown_without_loading_the_page_again(
    browser_page: Page, copy_page_url: str
):
    """
    A phone without a connection still shows the next command, and never the one before.
    """
    browser_page.goto(f"{copy_page_url}#first")
    browser_page.evaluate("window.isSameDocument = true")

    browser_page.goto(f"{copy_page_url}#second")

    expect(part(page=browser_page, attribute=CopyPageAttribute.COMMAND)).to_have_text(
        "second"
    )
    assert browser_page.evaluate("window.isSameDocument")


def test_nothing_is_copied_before_the_button_is_pressed(
    browser_page: Page, copy_page_url: str
):
    """
    A link alone never changes the clipboard.
    """
    browser_page.goto(f"{copy_page_url}#command")

    assert browser_page.evaluate("window.copiedTexts") == []


# %% no command in the address


@pytest.mark.parametrize("fragment", ["", "#", "#%20", "#cut%F0%9F"])
def test_an_address_without_a_readable_command_offers_nothing_to_copy(
    browser_page: Page, copy_page_url: str, fragment: str
):
    """
    An address holding no command, or one cut inside a character, says so.
    """
    browser_page.goto(f"{copy_page_url}{fragment}")

    expect(
        part(page=browser_page, attribute=CopyPageAttribute.NO_COMMAND)
    ).to_be_visible()
    expect(
        part(page=browser_page, attribute=CopyPageAttribute.COPY_BUTTON)
    ).to_be_hidden()


def test_an_unreadable_address_opened_after_a_command_no_longer_offers_that_command(
    browser_page: Page, copy_page_url: str
):
    """
    The command of the address before is never copied for the one opened now.
    """
    browser_page.goto(f"{copy_page_url}#command")

    browser_page.goto(f"{copy_page_url}#cut%F0%9F")

    expect(
        part(page=browser_page, attribute=CopyPageAttribute.COPY_BUTTON)
    ).to_be_hidden()
