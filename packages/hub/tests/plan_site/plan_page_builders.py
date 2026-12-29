"""
Build the plan pages the plan page suites render.
"""

from __future__ import annotations

from enum import Enum

from basstler.github.pull_request_state import (
    LivePullRequests,
    PullRequestRecord,
    PullRequestsByRepository,
)
from basstler.github.repository import Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.dependencies import (
    PlanDirectory,
)
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model import ItemStatus, ReferenceSource
from basstler.plan.structure import Item, Plan, Track, Wave
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.site_assets import SiteAssets
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.plan_page import PlanPage
from basstler.plan_site.published_plan_pages import PublishedPlanPages
from basstler_testing.constants.paths import (
    DatasetLocation,
    RepositoryLocation,
    SkillDirectory,
)
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.fixture_plans import (
    PLAN_UNDER_TEST_ID,
    PLAN_UNDER_TEST_REPOSITORY,
    FixturePlanId,
    ForeignItemId,
    fixture_pull_request_number,
    fixture_repository,
)

# %% builders


class SampleSiteAssets(Enum):
    """
    The files the pages under test link, each member as one site serves them.
    """

    SAMPLE_SITE = SiteAssets(
        stylesheet_url=f"{SiteSampleText.SITE_URL}{SiteFile.STYLESHEET.as_posix()}",
        logo_url=f"{SiteSampleText.SITE_URL}{SiteFile.LOGO.as_posix()}",
    )
    """
    On the site at :attr:`SiteSampleText.SITE_URL`.
    """

    BESIDE_THE_PAGE = SiteAssets(
        stylesheet_url=SiteFile.STYLESHEET.as_posix(),
        logo_url=SiteFile.LOGO.as_posix(),
    )
    """
    In the directory of a page opened from disk.
    """


SITE_PLAN_PAGES = PublishedPlanPages(
    site_address=SiteAddress(site_url="https://plans.example/"),
    notes_repository=Repository.parse(text="owner/repo"),
)
"""
Where a test's site publishes plan pages, the rendered plan's notes being
``owner/repo``'s.
"""

EXAMPLE_DIRECTORY = RepositoryLocation.PLUGIN / SkillDirectory.PLAN_CREATE / "example"
"""
The committed sample plan example-walkthrough.md describes.
"""


def make_renderer(
    items: list[Item],
    pull_requests_by_repository: PullRequestsByRepository | None = None,
    plan_directory: PlanDirectory | None = None,
    published_plan_pages: PublishedPlanPages | None = None,
) -> PlanPage:
    """
    Build one :class:`PlanPage` over an otherwise-empty test plan holding *items*.

    :param items: The plan's items.
    :param pull_requests_by_repository: Live pull request state, or ``{}`` if omitted.
    :param plan_directory: The plans a cross-plan reference resolves against, or
        ``None`` for a plan whose dependencies are all its own.
    :param published_plan_pages: Where other plans' pages are published, or ``None``
        when plan pages have no known address.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[],
        tracks=[],
        items=items,
    )
    return PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository or {}
        ),
        plan_directory=plan_directory,
        published_plan_pages=published_plan_pages,
    )


def item(
    identifier: str,
    status: ItemStatus,
    pull_request_number: int | None = None,
    depends_on: list[str] | None = None,
    difficulty: ItemDifficulty | None = None,
    sources: list[ReferenceSource] | None = None,
) -> Item:
    """
    Build one :class:`Item` whose title, branch and id are all *identifier*, on one
    fixed track.
    """
    return Item(
        title=identifier,
        branch=identifier,
        track="track-1",
        status=status,
        id=identifier,
        pull_request_number=pull_request_number,
        depends_on=depends_on or [],
        difficulty=difficulty,
        sources=sources or [],
    )


def a_renderer_carding_one_item(record: PullRequestRecord) -> PlanPage:
    """
    :param record: The live state of the item's pull request.
    :return: A renderer over a plan whose one item is shown as a card in its track.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=[item("a", ItemStatus.IN_PROGRESS, pull_request_number=1)],
    )
    return PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={PLAN_UNDER_TEST_REPOSITORY: {"1": record}}
        ),
    )


FOREIGN_PULL_REQUESTS: PullRequestsByRepository = {
    Repository.parse(text=fixture_repository(FixturePlanId.OTHER)): {
        fixture_pull_request_number(
            FixturePlanId.OTHER, ForeignItemId.READY
        ): PullRequestRecord(state=RestPullRequestState.OPEN, draft=False),
        fixture_pull_request_number(
            FixturePlanId.OTHER, ForeignItemId.DRAFT
        ): PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
    }
}
"""
Live state for the fixture plan's own pull requests, keyed by that plan's
``default_repository`` rather than the rendered plan's.
"""


def make_renderer_over_plan_directory(
    items: list[Item],
    pull_requests_by_repository: PullRequestsByRepository | None = None,
    published_plan_pages: PublishedPlanPages | None = None,
) -> PlanPage:
    """
    Build a renderer whose cross-plan references resolve against the fixture plans
    directory.

    :param items: The rendered plan's items.
    :param pull_requests_by_repository: Live pull request state, or ``{}`` if omitted.
    :param published_plan_pages: Where other plans' pages are published, or ``None``
        when plan pages have no known address.
    """
    return make_renderer(
        items,
        pull_requests_by_repository,
        plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
        published_plan_pages=published_plan_pages,
    )


def renderer_with_cards(
    items: list[Item], published_plan_pages: PublishedPlanPages | None = None
) -> PlanPage:
    """
    Build a renderer over the fixture plans directory whose plan has the one track
    :func:`item` places every item on, so each item renders as a card.

    :param items: The rendered plan's items.
    :param published_plan_pages: Where other plans' pages are published, or ``None``
        when plan pages have no known address.
    """
    plan = Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=items,
    )
    return PlanPage(
        site_assets=SampleSiteAssets.SAMPLE_SITE.value,
        plan=plan,
        roadmap_text="",
        live_pull_requests=LivePullRequests(),
        plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
        published_plan_pages=published_plan_pages,
    )
