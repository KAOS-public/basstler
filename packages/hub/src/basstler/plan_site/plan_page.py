"""
Render one plan's page on the plan site: its waves as columns of item cards, with the
next steps its live pull-request state calls for.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from basstler.class_property import classproperty
from basstler.github.pull_request_state import LivePullRequests
from basstler.github.repository import GitHubAddress, Repository
from basstler.plan_site.locations import SiteTemplate
from basstler.plan.dependencies import DependencyResolver, PlanDirectory
from basstler.plan.model import ItemStatus
from basstler.plan.model_scale import ModelChoiceScale, ModelScale
from basstler.plan.repository_rules import RepositoryRules
from basstler.plan.structure import Item, Plan
from basstler.plan_site.published_plan_pages import HasPublishedPlanPages
from basstler.plan_site.cards import ItemCard, TrackSection, WaveSection
from basstler.plan_site.handover_button import HandoverButton
from basstler.plan_site.item_classifier import ItemClassifier
from basstler.plan_site.item_records import PlanItemRecords
from basstler.plan_site.plan_overview import NextSteps, PlanOverview
from basstler.plan_site.plan_page_header import PlanPageHeader
from basstler.plan_site.plan_page_vocabulary import PlanPageVocabulary
from basstler.plan_site.site_assets import HasSiteAssets
from basstler.plan_site.unnamed_repositories import HasUnnamedRepositories
from basstler.render_common import TemplatePage, render_markdown_to_html

# %% the rendered page


@dataclass(kw_only=True)
class RenderedPlanPage:
    """
    What rendering one plan's page produces.
    """

    html: str
    """
    The page.
    """

    overview: PlanOverview
    """
    The plan's state the page was rendered from.
    """

    cards_by_identifier: Mapping[str, ItemCard]
    """
    The card the page shows for each item, by item id.
    """

    item_records: PlanItemRecords
    """
    The item records the page was built from, which the open page compares re-read ones
    with.
    """

    handover_button: HandoverButton
    """
    The button copying the command that offers the plan to another person.
    """


# %% the plan page


@dataclass(kw_only=True)
class PlanPage(
    HasPublishedPlanPages, HasUnnamedRepositories, HasSiteAssets, TemplatePage
):
    """
    A plan's page on the site: one column per wave, each item a card with its status,
    pull request, CI, assignee and dependency chips, plus the plan's next steps.

    In the browser, the page reads every pull request's state from GitHub, shows it
    live, and shows the items no draft holds back any longer as startable.
    """

    api_root: str = GitHubAddress.API
    """
    Where the page's script reads GitHub's REST API.
    """

    plan: Plan
    """
    The plan being rendered.
    """

    roadmap_text: str
    """
    The plan's ``roadmap.md`` narrative content.
    """

    live_pull_requests: LivePullRequests
    """
    What was read of every repository referenced by the plan's items.
    """

    repository_rules: RepositoryRules = field(default_factory=RepositoryRules)
    """
    The rules every plan of the repository follows.
    """

    model_scale: ModelChoiceScale = ModelScale.STANDARD
    """
    The scale of the person building the site, whose choice each action button's picker
    preselects.
    """

    header: PlanPageHeader = field(default_factory=PlanPageHeader)
    """
    The links and dates the top of the page shows.
    """

    plan_directory: PlanDirectory | None = None
    """
    The other plans this plan's ``depends_on`` entries may name, if any were loaded.
    """

    item_records_url: str | None = None
    """
    Where the open page re-reads its plan's item records, ``None`` to never re-read
    them.
    """

    dependencies: DependencyResolver = field(init=False)
    """
    The resolver every reader of the plan's ``depends_on`` entries goes through.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.PLAN.name

    def __post_init__(self) -> None:
        """
        Resolve the plan's dependencies once, for every card on the page.
        """
        self.dependencies = DependencyResolver(
            plan=self.plan, plan_directory=self.plan_directory
        )

    def render(self) -> RenderedPlanPage:
        """
        :return: The rendered page, and the plan's state it shows.
        """
        item_records = PlanItemRecords.from_plan(plan=self.plan)
        cards_by_identifier = self._classify_items()
        next_steps = NextSteps.from_plan(plan=self.plan, dependencies=self.dependencies)
        overview = PlanOverview.from_plan(plan=self.plan, next_steps=next_steps)
        handover_button = self._handover_button()
        return RenderedPlanPage(
            html=self.render_template(
                **self._script_context(),
                **self._plan_context(),
                **self._next_steps_context(next_steps=next_steps),
                status_counts=overview.status_counts,
                cards_by_identifier=cards_by_identifier,
                handover_button=handover_button,
                item_records=item_records,
            ),
            overview=overview,
            cards_by_identifier=cards_by_identifier,
            handover_button=handover_button,
            item_records=item_records,
        )

    def _classify_items(self) -> dict[str, ItemCard]:
        """
        Fill in every item of the plan from the live pull requests.

        :return: Each item's card, by item id.
        """
        return ItemClassifier(
            plan=self.plan,
            live_pull_requests=self.live_pull_requests,
            dependencies=self.dependencies,
            published_plan_pages=self.published_plan_pages,
            unnamed_repositories=self.unnamed_repositories,
        ).classify()

    def _handover_button(self) -> HandoverButton:
        """
        :return: The button offering the plan, and those it depends on, to another
            person.
        """
        return HandoverButton(
            plan_identifiers=(
                self.plan.id,
                *self.dependencies.collect_plans_depended_on(),
            ),
            plan_repository=Repository.parse(text=self.plan.default_repository),
        )

    def _script_context(self) -> dict[str, Any]:
        """
        :return: What the template takes for the page's scripts, by name.
        """
        return {
            "script_template": SiteTemplate.PLAN_SCRIPT.name,
            "copy_command_script_template": SiteTemplate.COPY_COMMAND_SCRIPT.name,
            "live_state_script_template": SiteTemplate.LIVE_STATE_SCRIPT.name,
            "recheck_script_template": SiteTemplate.PLAN_PULL_REQUEST_RECHECK_SCRIPT.name,
            "item_records_script_template": SiteTemplate.PLAN_ITEM_RECORDS_SCRIPT.name,
            "item_records_url": self.item_records_url,
            "vocabulary": PlanPageVocabulary(api_root=self.api_root),
        }

    def _plan_context(self) -> dict[str, Any]:
        """
        :return: What the template takes of the plan, its items classified, and of the
            page around it, by name.
        """
        return {
            "site_assets": self.site_assets,
            "plan": self.plan,
            "header": self.header,
            "item_statuses": list(ItemStatus),
            "drift_items": self.plan.drifted_items,
            "roadmap_html": render_markdown_to_html(self.roadmap_text),
            "repository_rules": self.repository_rules.rules,
            "waves": self._wave_sections(),
            "model_scales": list(ModelScale),
            "owner_model_scale": self.model_scale,
        }

    @staticmethod
    def _next_steps_context(*, next_steps: NextSteps) -> dict[str, Any]:
        """
        :param next_steps: What the plan calls for next.
        :return: What the template takes of it, by name.
        """
        return {
            "ready_to_start": next_steps.ready_to_start,
            "blocker_maybe_cleared": next_steps.blocker_maybe_cleared,
            "held_by_blocker": next_steps.held_by_blocker,
            "ready_to_review": next_steps.ready_to_review,
        }

    def _wave_sections(self) -> list[WaveSection]:
        """
        :return: One section per wave, each holding its tracks and their items.
        """
        items_by_track: dict[str, list[Item]] = {}
        for item in self.plan.items:
            items_by_track.setdefault(item.track, []).append(item)
        return [
            WaveSection(
                wave=wave,
                tracks=[
                    TrackSection.from_track(
                        track=track, track_items=items_by_track.get(track.id, [])
                    )
                    for track in self.plan.tracks
                    if track.wave == wave.id
                ],
            )
            for wave in self.plan.waves
        ]
