"""
Tests for the owner's day as one file: it asks no server for anything, and is never
written into a site.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from basstler_testing.constants.paths import BrowserScript
from playwright.sync_api import Page

from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.exceptions import PrivatePageInSite
from basstler.plan_site.private_day.private_day_panel import PrivateDayAttribute
from basstler.plan_site.private_page_command import write_private_page
from basstler.text_file import TextFile

from .private_day_making import MONDAY, PrivateMorning


@pytest.fixture
def morning(tmp_path: Path) -> PrivateMorning:
    """
    An invented person's morning.
    """
    return PrivateMorning.in_folder(folder=tmp_path / "morning")


def write_page(morning: PrivateMorning, output: Path) -> None:
    """
    :param morning: A morning.
    :param output: The file its page is written to.
    """
    write_private_page(
        daily_list=morning.daily_list,
        recommendations=morning.recommendations,
        private_folder=morning.private_folder,
        policy=morning.settings.policy,
        output=output,
        made_at=datetime(MONDAY.year, MONDAY.month, MONDAY.day, 5, tzinfo=UTC),
    )


def test_the_page_shows_the_day_without_asking_for_anything(
    browser_page: Page, morning: PrivateMorning, tmp_path: Path
):
    """
    The file itself is all it reads, and its script has no error.
    """
    output = tmp_path / "phone" / "day.html"
    write_page(morning, output)
    requested, errors = [], []
    browser_page.on("request", lambda request: requested.append(request.url))
    browser_page.on("pageerror", lambda error: errors.append(error.message))
    browser_page.set_viewport_size({"width": 390, "height": 844})
    browser_page.goto(output.as_uri())

    day = morning.day
    assert [
        task.get_attribute(PrivateDayAttribute.WORK)
        for task in browser_page.locator(".recommended-task").all()
    ] == [
        task.written_name
        for task in (
            *day.today,
            *(task for area in day.other_tasks for task in area.tasks),
        )
    ]
    assert (requested, errors) == ([output.as_uri()], [])
    assert browser_page.evaluate(
        TextFile(path=BrowserScript.PAGE_FITS_ITS_WIDTH).read()
    )


def test_its_buttons_copy_in_the_file_too(
    browser_page: Page, morning: PrivateMorning, tmp_path: Path
):
    """
    The first task's, a decision to prepare.
    """
    output = tmp_path / "day.html"
    write_page(morning, output)
    browser_page.add_init_script(path=BrowserScript.CLIPBOARD_RECORDER)
    browser_page.goto(output.as_uri())
    [first, *_] = morning.day.today
    browser_page.get_by_role("button", name=first.action.label).first.click()

    assert browser_page.evaluate("window.copiedTexts") == [first.action.copied_text]
    assert browser_page.get_by_text(first.action.pasting_hint).is_visible()


def test_the_file_says_when_its_day_is_over(
    browser_page: Page, morning: PrivateMorning, tmp_path: Path
):
    """
    It has no Refresh to name.
    """
    output = tmp_path / "day.html"
    write_page(morning, output)
    after = MONDAY + timedelta(days=1)
    browser_page.clock.install(time=datetime(after.year, after.month, after.day, 7))

    browser_page.goto(output.as_uri())

    assert browser_page.get_by_text("This list is from").inner_text() == (
        "This list is from 21 January."
    )


def test_two_pages_from_the_same_files_and_time_are_the_same(
    morning: PrivateMorning, tmp_path: Path
):
    """
    Also with work that no page shows.
    """
    idea = morning.add_idea_without_a_page()
    outputs = (tmp_path / "first.html", tmp_path / "second.html")
    for output in outputs:
        write_page(morning, output)

    first, second = (TextFile(path=output).read() for output in outputs)

    assert first == second
    assert f"<li>{idea.title}</li>" in first


@pytest.mark.parametrize("marker", [SiteFile.NO_JEKYLL, SiteFile.DIGEST])
def test_a_site_never_gets_the_page(
    morning: PrivateMorning, tmp_path: Path, marker: SiteFile
):
    """
    Not in the folder a site was built into, and not below it, where a deploy would
    publish it.
    """
    site_folder = tmp_path / "site"
    site_folder.mkdir()
    TextFile(path=site_folder / marker).write(text="")
    output = site_folder / "owner" / "day.html"
    with pytest.raises(PrivatePageInSite) as refused:
        write_page(morning, output)

    assert refused.value == PrivatePageInSite(file=output, site_folder=site_folder)
    assert not output.exists()


@pytest.mark.parametrize(
    ("link", "target", "output"),
    [
        ("notes", "site/owner", "notes/day.html"),
        ("day.html", "site/day.html", "day.html"),
        ("site/day.html", "day.html", "site/day.html"),
    ],
    ids=["a folder of the site", "a file of the site", "a link in the site"],
)
def test_a_link_leads_no_page_into_a_site(
    morning: PrivateMorning, tmp_path: Path, link: str, target: str, output: str
):
    """
    Neither the file nor its folder may stand for a place in one.
    """
    site_folder = tmp_path / "site"
    (site_folder / "owner").mkdir(parents=True)
    TextFile(path=site_folder / SiteFile.NO_JEKYLL).write(text="")
    (tmp_path / link).symlink_to(tmp_path / target)

    with pytest.raises(PrivatePageInSite) as refused:
        write_page(morning, tmp_path / output)

    assert refused.value.site_folder == site_folder
    assert not (tmp_path / output).is_file()


def test_a_page_written_over_a_hard_link_leaves_the_sites_file_alone(
    morning: PrivateMorning, tmp_path: Path
):
    """
    The site's file keeps its content, for the page is a file of its own.
    """
    public = TextFile(path=tmp_path / "site" / SiteFile.PAGE)
    public.path.parent.mkdir()
    public.write(text="public")
    output = tmp_path / "day.html"
    output.hardlink_to(public.path)

    write_page(morning, output)

    assert public.read() == "public"
    assert not output.samefile(public.path)


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_a_page_written_over_a_link_goes_where_it_leads(
    morning: PrivateMorning, tmp_path: Path
):
    """
    Such as a folder that is copied to a phone; the link stays.
    """
    target = tmp_path / "phone.html"
    output = tmp_path / "day.html"
    output.symlink_to(target)

    write_page(morning, output)

    assert output.is_symlink()
    assert target.is_file()
