"""
Tests for a plan page whose texts hold words wider than a phone, in the browser.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from basstler_testing.constants.paths import BrowserScript
from playwright.sync_api import Page

from basstler.github.pull_request_state import LivePullRequests
from basstler.plan.model import ItemStatus
from basstler.plan.structure import Plan, Track, Wave
from basstler.plan_site.hub_page import SiteStylesheet
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.plan_page import PlanPage
from basstler.text_file import TextFile

from .plan_page_builders import item
from .test_recommendations import PHONE_VIEWPORT

LONG_WORD = "https://example.org/" + "a_long_path_without_a_space" * 6
"""
A word wider than a phone's screen, as an address often is.
"""

ITEM = item("a", ItemStatus.IN_PROGRESS)
"""
An item whose every text is short.
"""

PLAN = Plan(
    id="plan",
    title="Plan",
    description="desc",
    default_repository="owner/repo",
    waves=[Wave(id="wave-1", name="Wave One")],
    tracks=[Track(id=ITEM.track, name="Track One", wave="wave-1")],
    items=[ITEM],
)
"""
A plan whose every text is short.
"""


@pytest.mark.parametrize(
    ("plan", "roadmap"),
    [
        pytest.param(replace(PLAN, title=LONG_WORD), "", id="title"),
        pytest.param(replace(PLAN, description=LONG_WORD), "", id="description"),
        *(
            pytest.param(replace(PLAN, items=[changed]), "", id=name)
            for name, changed in {
                "item-title": replace(ITEM, title=LONG_WORD),
                "item-notes": replace(ITEM, notes=LONG_WORD),
                "item-blocker": replace(ITEM, blockers=[LONG_WORD]),
                "item-dependency": replace(ITEM, depends_on=[LONG_WORD]),
            }.items()
        ),
        pytest.param(PLAN, LONG_WORD, id="roadmap-text"),
        pytest.param(PLAN, f"    {LONG_WORD}", id="roadmap-code"),
        pytest.param(PLAN, f"| a |\n| --- |\n| `{LONG_WORD}` |", id="roadmap-table"),
    ],
)
def test_a_long_word_leaves_the_page_no_wider_than_a_phone(
    browser_page: Page, tmp_path: Path, plan: Plan, roadmap: str
):
    """
    A page wider than the screen has to be pushed sideways to be read at all.
    """
    page_file = tmp_path / SiteFile.PAGE
    TextFile(path=tmp_path / SiteFile.STYLESHEET).write(text=SiteStylesheet().render())
    TextFile(path=page_file).write(
        text=PlanPage(
            stylesheet_url=SiteFile.STYLESHEET.as_posix(),
            plan=plan,
            roadmap_text=roadmap,
            live_pull_requests=LivePullRequests(pull_requests_by_repository={}),
        )
        .render()
        .html
    )
    browser_page.set_viewport_size(PHONE_VIEWPORT)

    browser_page.goto(page_file.as_uri())
    for summary in browser_page.locator("summary").all():
        summary.click()

    assert browser_page.evaluate(
        TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read()
    )
