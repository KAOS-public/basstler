"""
Tests for opening a plan page at the address of one of its items in the browser.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from basstler.github.pull_request_state import LivePullRequests
from basstler.plan.model import ItemStatus
from basstler.plan.structure import Plan, Track, Wave
from basstler.plan_site.hub_page import SiteStylesheet
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.plan_page import PlanPage
from basstler.text_file import TextFile

from .plan_page_builders import SampleSiteAssets, item


@pytest.mark.parametrize("identifier", ["plain-item", "größe-prüfen", "a b", "100%"])
def test_an_address_naming_a_done_item_shows_its_card(
    browser_page: Page, tmp_path: Path, identifier: str
):
    """
    A done item is hidden until its own address asks for it, whatever characters its
    identifier holds.
    """
    linked = item(identifier, ItemStatus.DONE)
    plan = Plan(
        id="plan",
        title="Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id=linked.track, name="Track One", wave="wave-1")],
        items=[linked],
    )
    page_file = tmp_path / SiteFile.PAGE
    TextFile(path=tmp_path / SiteFile.STYLESHEET).write(text=SiteStylesheet().render())
    TextFile(path=page_file).write(
        text=PlanPage(
            site_assets=SampleSiteAssets.BESIDE_THE_PAGE.value,
            plan=plan,
            roadmap_text="",
            live_pull_requests=LivePullRequests(pull_requests_by_repository={}),
        )
        .render()
        .html
    )

    browser_page.goto(f"{page_file.as_uri()}#{linked.anchor}")

    expect(browser_page.locator("#show-done-toggle")).to_be_checked()
