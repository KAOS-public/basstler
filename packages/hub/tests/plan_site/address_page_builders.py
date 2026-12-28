"""
Pages that show what their address holds, written to disk for the browser to open.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from playwright.sync_api import Locator, Page

from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.address_page import AddressPage
from basstler.text_file import TextFile
from basstler_testing.constants.site import SiteSampleText

from .plan_page_builders import SampleSiteAssets


def write_address_page(*, page_type: type[AddressPage], directory: Path) -> str:
    """
    :param page_type: The kind of page to write.
    :param directory: The directory it is written into.
    :return: The page's address, holding nothing yet.
    """
    page_file = directory / SiteFile.PAGE
    TextFile(path=page_file).write(
        text=page_type(
            site_assets=SampleSiteAssets.BESIDE_THE_PAGE.value,
            hub_url=SiteSampleText.SITE_URL,
        ).render()
    )
    return page_file.as_uri()


def find_part(*, page: Page, attribute: StrEnum) -> Locator:
    """
    :return: The part of the opened page *attribute* marks.
    """
    return page.locator(f"[{attribute}]")
