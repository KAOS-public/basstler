"""
Tests for the builds of the local site telling how far they are, to the terminal and to
the page a browser shows meanwhile.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from basstler.plan_site.build_progress import (
    BuildProgress,
    BuildStep,
    LatestProgress,
    StepProgress,
    UnreadSource,
)
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import LocalBuildAttribute, LocalSite, SiteBuild

from .test_local_server import answering
from .test_local_site import NumberedBuild
from .test_private_hub import PHONE_WIDTH

# %% what serve follows


@pytest.mark.parametrize("has_private_folder", [True, False])
def test_serve_follows_every_build_and_asks_for_a_day_where_there_is_one(
    tmp_path: Path, has_private_folder: bool
):
    """
    Without a private folder nothing asks for a build of its own.
    """
    settings = ServeSettings(private_folder=tmp_path if has_private_folder else None)
    readers = (LatestProgress(),)

    site = settings.local_site(progress_readers=readers)

    builds = [site.site_build]
    if has_private_folder:
        builds.append(site.requested_build)
        assert site.daily_request.place.private_folder == tmp_path
    else:
        assert (site.requested_build, site.daily_request) == (None, None)
    assert all(build.progress_readers == readers for build in builds)


def test_the_pages_of_serve_show_what_its_builds_tell(tmp_path: Path):
    """
    Beside the terminal.
    """
    terminal_progress = LatestProgress()
    progress = BuildProgress(
        steps=(StepProgress(description=BuildStep.FETCH_PLANS.value),)
    )

    with ServeSettings(port=0, private_folder=tmp_path).local_server(
        terminal_progress=terminal_progress, notice=None, update=None
    ) as server:
        for build in (server.site.site_build, server.site.requested_build):
            for reader in build.progress_readers:
                reader.show(progress=progress)
            shown = (server.latest_progress.progress, terminal_progress.progress)
            assert shown == (progress, progress)
            for reader in build.progress_readers:
                reader.finish(failure=None)


# %% the page before the first site


@dataclass(kw_only=True)
class ReleasedBuild(SiteBuild):
    """
    Builds once the test lets it.
    """

    build_then: NumberedBuild = field(default_factory=NumberedBuild)
    """
    What it builds by.
    """

    released: threading.Event = field(default_factory=threading.Event)
    """
    Set by the test.
    """

    def build(self, *, output: Path) -> str | None:
        self.released.wait(timeout=20)
        return self.build_then.build(output=output)


@pytest.fixture
def first_build() -> ReleasedBuild:
    """
    The build of a site that was never built.
    """
    return ReleasedBuild()


@pytest.fixture
def latest_progress() -> LatestProgress:
    """
    How far that build is.
    """
    return LatestProgress(
        progress=BuildProgress(
            steps=(
                StepProgress(
                    description=BuildStep.LIST_REPOSITORIES.value,
                    done_count=12,
                    seconds=1.5,
                ),
                StepProgress(
                    description=BuildStep.FETCH_PLANS.value,
                    done_count=3,
                    total_count=12,
                ),
            ),
            unread_sources=(
                UnreadSource(name="bakery/recipes", reason="it wants a <password>"),
            ),
        )
    )


@pytest.fixture
def first_page(
    tmp_path: Path,
    first_build: ReleasedBuild,
    latest_progress: LatestProgress,
    browser_page: Page,
) -> Iterator[Page]:
    """
    What a phone shows at once while it is built.
    """
    site = LocalSite(site_build=first_build, directory=tmp_path / "builds")
    server = LocalSiteServer(
        site=site,
        port=0,
        rebuild_poll_interval=timedelta(milliseconds=50),
        latest_progress=latest_progress,
    )
    browser_page.set_viewport_size({"width": PHONE_WIDTH, "height": 844})
    browser_page.route(f"{server.url}**", lambda route: route.continue_())
    with answering(server):
        site.start()
        browser_page.goto(server.url)
        yield browser_page
        first_build.released.set()
        site.idle.wait(timeout=20)


def test_the_first_page_shows_every_step_and_turns_into_the_site(
    first_page: Page, first_build: ReleasedBuild, latest_progress: LatestProgress
):
    """
    It moves on without being loaded again, and fits a phone.
    """
    shown = first_page.locator(f"[{LocalBuildAttribute.PROGRESS}]")
    for step in latest_progress.progress.steps:
        expect(shown.get_by_text(step.description)).to_be_visible()
        expect(shown.get_by_text(step.measure)).to_be_visible()
    expect(first_page.get_by_role("heading", name="Building your site")).to_be_visible()
    expect(first_page.get_by_role("button", name="Refresh")).to_have_count(0)
    expect(
        first_page.locator(f"[{LocalBuildAttribute.REBUILDING_NOTE}]")
    ).to_have_count(0)
    [unread] = latest_progress.progress.unread_sources
    expect(shown.get_by_text(unread.sentence)).to_be_visible()
    assert first_page.evaluate("document.documentElement.scrollWidth") <= PHONE_WIDTH

    latest_progress.show(
        progress=BuildProgress(
            steps=(StepProgress(description=BuildStep.WRITE_HUB_PAGE.value),)
        )
    )
    expect(shown.get_by_text(BuildStep.WRITE_HUB_PAGE)).to_be_visible()
    first_build.released.set()

    expect(first_page.locator("body")).to_contain_text("build 1")
    expect(shown).to_be_empty()


def test_the_first_page_says_why_there_is_no_site(
    first_page: Page, first_build: ReleasedBuild
):
    """
    And offers to try again.
    """
    first_build.build_then.failure = "the registry cannot be read"

    first_build.released.set()

    expect(first_page.get_by_text(first_build.build_then.failure)).to_be_visible()
    expect(first_page.get_by_role("button", name="Refresh")).to_be_visible()
    expect(first_page.get_by_role("progressbar")).to_have_count(0)


def test_the_page_names_in_one_line_how_much_could_not_be_read(
    first_page: Page, latest_progress: LatestProgress
):
    """
    What and why is there for who asks, and stays open while the build goes on.
    """
    unread = tuple(
        UnreadSource(name=name, reason=f"The {name} door is locked. Ask for the key.")
        for name in ("bakery/recipes", "garden/plants")
    )
    steps = latest_progress.progress.steps
    latest_progress.show(progress=BuildProgress(steps=steps, unread_sources=unread))
    shown = first_page.locator(f"[{LocalBuildAttribute.PROGRESS}]")
    summary = shown.get_by_text(latest_progress.progress.unread_summary)

    expect(summary).to_be_visible()
    for source in unread:
        expect(shown.get_by_text(source.sentence, exact=True)).to_be_hidden()

    summary.click()
    latest_progress.show(progress=BuildProgress(steps=steps[:1], unread_sources=unread))

    expect(shown.get_by_text(steps[1].description)).to_have_count(0)
    for source in unread:
        expect(shown.get_by_text(source.sentence, exact=True)).to_be_visible()
