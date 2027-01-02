"""
Render the plan site's hub and repository pages, the stylesheet every page links, and
the record of what a build left out.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode

from basstler.class_property import classproperty
from basstler.github.client import PageParameter
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_access import (
    MAXIMUM_PULL_REQUESTS_PER_PAGE,
    ListingParameter,
    PullRequestListState,
)
from basstler.plan_site.cards import PlanTimeAttribute
from basstler.plan_site.local_site import LocalBuildAttribute
from basstler.plan_site.locations import SiteTemplate
from basstler.plan.model import ItemStatus, SetAside
from basstler.plan.structure import Item, Plan, ProgressStage
from basstler.plan_site.recommendations import (
    HubTab,
    RankingAddressParameter,
    RankingPanel,
    RankingPanelAttribute,
    RankingStorageKey,
)
from basstler.recommender.day_list import EmptyQueue
from basstler.recommender.work_ranker import DayQueueBasis
from basstler.plan_site.site_assets import HasSiteAssets
from basstler.plan_site.site_vocabulary import LiveStateVocabulary
from basstler.render_common import TemplatePage

# %% what a card's script reads


class ProgressCardAttribute(StrEnum):
    """
    The attributes that mark what a progress card's script recounts and rewrites.
    """

    COUNTED_ITEMS = "data-counted-items"
    """
    The :class:`CountedItem` entries a card counts.
    """

    PROGRESS = "data-progress-label"
    """
    The card's progress label.
    """

    STAGE_LABEL = "data-stage-label"
    """
    One stage's share label, naming the :class:`ProgressStage`.
    """

    STAGE_BAR = "data-stage-bar"
    """
    One stage's bar segment, naming the :class:`ProgressStage`.
    """

    LABEL_FORMAT = "data-label-format"
    """
    The label a count or share is written into, with a :class:`LabelPlaceholder`.
    """

    WIDTH_FORMAT = "data-width-format"
    """
    The CSS width a bar segment's share is written into, with a
    :class:`LabelPlaceholder`.
    """

    FINISHED = "data-live-progress-finished"
    """
    Set on the page once every card is recounted.
    """


class SetAsidePlanAttribute(StrEnum):
    """
    The attributes that mark a repository index's plans set aside, which the index
    hides until its checkbox shows them.
    """

    PLAN = "data-set-aside-plan"
    """
    The hidden card of a plan set aside.
    """

    TOGGLE = "data-show-set-aside-plans"
    """
    The checkbox showing the plans set aside.
    """


class LabelPlaceholder(StrEnum):
    """
    The placeholders a label format holds for the numbers a card counts.
    """

    DONE = "{done}"
    """
    How many items are done.
    """

    PERCENTAGE = "{percentage}"
    """
    A stage's share of the items, as a percentage.
    """


@dataclass(frozen=True, kw_only=True)
class CountedItem:
    """
    One item a card counts, as its script recounts it live.
    """

    status: ItemStatus
    """
    The item's status as built.
    """

    reached_stages: list[ProgressStage]
    """
    The stages the item reached as built, earliest first.
    """

    listing_url: str | None
    """
    The first page of every pull request of the repository the item's pull request is
    in, or ``None`` without a pull request.
    """

    number: int | None
    """
    The item's pull request number, or ``None`` without a pull request.
    """

    @classmethod
    def from_item(cls, *, item: Item) -> CountedItem:
        """
        :param item: A classified item.
        :return: What a card counts of it.
        """
        reference = item.pull_request_reference
        if reference is None:
            return cls(
                status=item.status,
                reached_stages=item.reached_stages,
                listing_url=None,
                number=None,
            )
        query = urlencode(
            {
                ListingParameter.STATE: PullRequestListState.ALL.state_parameter_value,
                ListingParameter.PAGE_SIZE: MAXIMUM_PULL_REQUESTS_PER_PAGE,
            }
        )
        return cls(
            status=item.status,
            reached_stages=item.reached_stages,
            listing_url=(
                f"{GitHubAddress.API}/{reference.repository.pull_requests_path}?{query}"
            ),
            number=reference.number,
        )

    @classmethod
    def from_plan(cls, *, plan: Plan) -> list[CountedItem]:
        """
        :param plan: A plan whose items are classified.
        :return: What a card counts of the plan: every item it lists, those set aside
            left out unless the whole plan is, and every item that landed and was
            dropped from it, which reached every stage.
        """
        counted = plan.items if plan.set_aside is not None else plan.items_worked_on
        landed = cls(
            status=ItemStatus.DONE,
            reached_stages=list(ProgressStage),
            listing_url=None,
            number=None,
        )
        return [
            *(cls.from_item(item=item) for item in counted),
            *[landed] * plan.landed_item_count,
        ]


# %% the cards a page lists


@dataclass(frozen=True, kw_only=True)
class StageShare:
    """
    The share of a card's items that reached one :class:`ProgressStage`.
    """

    stage: ProgressStage
    """
    The stage measured.
    """

    percentage: float
    """
    The share of items that reached :attr:`stage`, from 0 to 100.
    """

    @classproperty
    def label_decimal_places(cls) -> int:
        """
        How many decimal places :attr:`label` writes the percentage with.
        """
        return 0

    @classproperty
    def width_decimal_places(cls) -> int:
        """
        How many decimal places :attr:`width` writes the percentage with.
        """
        return 1

    @property
    def label_format(self) -> str:
        """
        :attr:`label` with :attr:`LabelPlaceholder.PERCENTAGE` for the percentage.
        """
        return f"{LabelPlaceholder.PERCENTAGE}% {self.stage}"

    @property
    def label(self) -> str:
        """
        The share as text, such as ``40% started``.
        """
        return self.label_format.replace(
            LabelPlaceholder.PERCENTAGE,
            f"{self.percentage:.{self.label_decimal_places}f}",
        )

    @classproperty
    def width_format(cls) -> str:
        """
        :attr:`width` with :attr:`LabelPlaceholder.PERCENTAGE` for the percentage.
        """
        return f"{LabelPlaceholder.PERCENTAGE}%"

    @property
    def width(self) -> str:
        """
        The share as the CSS width of its bar segment.
        """
        return self.width_format.replace(
            LabelPlaceholder.PERCENTAGE,
            f"{self.percentage:.{self.width_decimal_places}f}",
        )


@dataclass(kw_only=True)
class ProgressCard(ABC):
    """
    One card on a site page: a heading, a progress label and a bar showing how many items
    are started, reviewed and done, for a plan or for a repository.
    """

    counted_items: list[CountedItem] = field(default_factory=list)
    """
    The items the card counts, which the page's script recounts live.
    """

    @staticmethod
    def items_over(*, cards: Sequence[ProgressCard]) -> list[CountedItem]:
        """
        :param cards: The cards a larger card stands for.
        :return: Every item they count, in their order.
        """
        return [item for card in cards for item in card.counted_items]

    def count_reaching(self, *, stage: ProgressStage) -> int:
        """
        :param stage: A progress stage.
        :return: How many of the card's items reached *stage*.
        """
        return sum(stage in item.reached_stages for item in self.counted_items)

    @property
    def total(self) -> int:
        """
        How many items the card counts.
        """
        return len(self.counted_items)

    @property
    def done(self) -> int:
        """
        How many items are done.
        """
        return self.count_reaching(stage=ProgressStage.DONE)

    @property
    def started(self) -> int:
        """
        How many items have begun: see :attr:`Item.is_started`.
        """
        return self.count_reaching(stage=ProgressStage.STARTED)

    @property
    def reviewed(self) -> int:
        """
        How many items' pull requests are past their author's review: see
        :attr:`Item.is_reviewed`.
        """
        return self.count_reaching(stage=ProgressStage.REVIEWED)

    @classproperty
    def card_css_class(cls) -> str:
        """
        The CSS class every card carries.
        """
        return "plan-card"

    @classproperty
    def complete_css_class(cls) -> str:
        """
        The CSS class a card adds once every item is done.
        """
        return "complete"

    @classproperty
    def stage_label_separator(cls) -> str:
        """
        What separates the stage share labels.
        """
        return " · "

    @property
    @abstractmethod
    def progress_label_format(self) -> str:
        """
        :attr:`progress_label` with :attr:`LabelPlaceholder.DONE` for the done count.
        """

    @property
    def progress_label(self) -> str:
        """
        The human-readable progress shown on the card.
        """
        return self.progress_label_format.replace(LabelPlaceholder.DONE, str(self.done))

    @property
    def is_complete(self) -> bool:
        """
        Whether every item is done.
        """
        return self.total > 0 and self.done == self.total

    def percentage_of(self, *, count: int) -> float:
        """
        :param count: How many of the card's items to express as a share.
        :return: *count*'s share of :attr:`total`, from 0 to 100.
        """
        return (count / self.total * 100) if self.total else 0.0

    @property
    def stage_shares(self) -> list[StageShare]:
        """
        The share of items that reached each :class:`ProgressStage`, earliest stage
        first.
        """
        return [
            StageShare(
                stage=stage,
                percentage=self.percentage_of(count=self.count_reaching(stage=stage)),
            )
            for stage in ProgressStage
        ]

    @property
    def labelled_stage_shares(self) -> list[StageShare]:
        """
        The started and reviewed :attr:`stage_shares`, none when there are no items; the
        done share is left to :attr:`progress_label`.
        """
        if not self.total:
            return []
        return [
            share
            for share in self.stage_shares
            if share.stage is not ProgressStage.DONE
        ]

    @property
    def stage_shares_label(self) -> str | None:
        """
        The :attr:`labelled_stage_shares` as text, or ``None`` when there are none.
        """
        if not self.labelled_stage_shares:
            return None
        return self.stage_label_separator.join(
            share.label for share in self.labelled_stage_shares
        )

    @property
    def css_class(self) -> str:
        """
        The card's CSS class list: :attr:`card_css_class`, plus
        :attr:`complete_css_class` once every item is done.
        """
        if self.is_complete:
            return f"{self.card_css_class} {self.complete_css_class}"
        return self.card_css_class


@dataclass(kw_only=True)
class PlanSummary(ProgressCard):
    """
    One plan's card on its repository's index.
    """

    id: str
    """
    The plan's identifier: a short kebab-case slug such as ``rdr-refactor``, which is also
    its directory name and the ``<plan-id>`` a person types.
    """

    title: str
    """
    The plan's display title.
    """

    description: str
    """
    A one-line description shown under the title.
    """

    page_url: str | None = None
    """
    The address of the plan's page on the site, or ``None`` when it has none.
    """

    set_aside: SetAside | None = None
    """
    Why the whole plan is not worked on for now, ``None`` while it is.
    """

    @property
    def progress_label_format(self) -> str:
        if not self.total:
            return "no items yet"
        return f"{LabelPlaceholder.DONE} / {self.total} done"


# %% the pages


@dataclass(frozen=True, kw_only=True)
class SkippedPage:
    """
    A part of the site the build left out, and why.
    """

    repository: Repository
    """
    The repository left out, or holding the plan left out.
    """

    plan_id: str | None = None
    """
    The plan left out, ``None`` for the whole repository.
    """

    reason: str
    """
    Why it was left out.
    """

    @property
    def site_path(self) -> str:
        """
        Where it would have been published below the site's address.
        """
        if self.plan_id is None:
            return str(self.repository)
        return f"{self.repository}/{self.plan_id}"


@dataclass(kw_only=True)
class RepositorySummary(ProgressCard):
    """
    One repository's card on the hub, counting the items of every one of its plans.
    """

    name: str
    """
    The repository, as ``owner/repo``.
    """

    index_url: str | None
    """
    The repository's own index page, or ``None`` when its notes could not be read.
    """

    plans: list[PlanSummary] = field(default_factory=list)
    """
    The repository's plans.
    """

    skipped_plans: list[SkippedPage] = field(default_factory=list)
    """
    The repository's plans the build left out.
    """

    left_out_reason: str | None = None
    """
    Why the build left the whole repository out, ``None`` when it published it.
    """

    @classmethod
    def over_plans(
        cls,
        *,
        name: str,
        index_url: str,
        plans: list[PlanSummary],
        skipped_plans: list[SkippedPage],
    ) -> RepositorySummary:
        """
        :param name: The repository, as ``owner/repo``.
        :param index_url: The repository's own index page.
        :param plans: The repository's published plans.
        :param skipped_plans: The repository's plans the build left out.
        :return: The repository's card, counting the items of every published plan
            not set aside.
        """
        repository = cls(name=name, index_url=index_url, plans=plans)
        return replace(
            repository,
            skipped_plans=skipped_plans,
            counted_items=cls.items_over(cards=repository.plans_worked_on),
        )

    @classmethod
    def left_out(cls, *, name: str, reason: str) -> RepositorySummary:
        """
        :param name: The repository, as ``owner/repo``.
        :param reason: Why the build left it out.
        :return: The repository's card, with no plans and no index to open.
        """
        return cls(name=name, index_url=None, left_out_reason=reason)

    @property
    def plans_worked_on(self) -> list[PlanSummary]:
        """
        The repository's plans not set aside.
        """
        return [plan for plan in self.plans if plan.set_aside is None]

    @property
    def set_aside_plans(self) -> list[PlanSummary]:
        """
        The repository's plans not worked on for now.
        """
        return [plan for plan in self.plans if plan.set_aside is not None]

    @property
    def progress_label_format(self) -> str:
        if self.left_out_reason is not None:
            return "plans not read"
        return f"{len(self.plans_worked_on)} plans · {LabelPlaceholder.DONE} / {self.total} items done"

    @property
    def skipped_pages(self) -> list[SkippedPage]:
        """
        Every part of this repository the build left out: its plans that failed
        validation, or the whole repository when the build left it out.
        """
        if self.left_out_reason is None:
            return self.skipped_plans
        return [
            SkippedPage(
                repository=Repository.parse(text=self.name), reason=self.left_out_reason
            )
        ]


@dataclass(kw_only=True)
class SiteSummary(ProgressCard):
    """
    The whole site at a glance: every repository's card, counting all their items.
    """

    repositories: list[RepositorySummary]
    """
    Every repository on the site, in the hub file's order.
    """

    number_of_unreadable_repositories: int = 0
    """
    How many listed repositories are missing since GitHub did not say who can read them.
    """

    @classmethod
    def over_repositories(
        cls,
        *,
        repositories: list[RepositorySummary],
        number_of_unreadable_repositories: int = 0,
    ) -> SiteSummary:
        """
        :param repositories: Every repository on the site.
        :param number_of_unreadable_repositories: How many listed repositories are
            missing since GitHub did not say who can read them.
        :return: The site's summary, counting every repository's items.
        """
        return cls(
            repositories=repositories,
            number_of_unreadable_repositories=number_of_unreadable_repositories,
            counted_items=cls.items_over(cards=repositories),
        )

    @property
    def unreadable_repositories_notice(self) -> str | None:
        """
        What to tell a reader about the repositories whose visibility could not be read,
        naming none since each may be private; ``None`` when there are none.
        """
        if not self.number_of_unreadable_repositories:
            return None
        return (
            "Listed repositories left out because GitHub did not say who can read them: "
            f"{self.number_of_unreadable_repositories}. Each may be private, misspelled "
            "in the hub file, or not reachable during this build."
        )

    @property
    def plan_count(self) -> int:
        """
        How many plans the site publishes, across every repository.
        """
        return sum(len(repository.plans) for repository in self.repositories)

    @property
    def skipped_pages(self) -> list[SkippedPage]:
        """
        Every plan and repository the build may name and left out, in the hub file's
        order.
        """
        return [
            page
            for repository in self.repositories
            for page in repository.skipped_pages
        ]

    @property
    def progress_label_format(self) -> str:
        return (
            f"{len(self.repositories)} repositories · {self.plan_count} plans · "
            f"{LabelPlaceholder.DONE} / {self.total} items done"
        )


# %% the pages


@dataclass(kw_only=True)
class SiteStylesheet(TemplatePage):
    """
    The one stylesheet every page of the site links.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.STYLESHEET.name

    def render(self) -> str:
        """
        :return: The stylesheet's text.
        """
        return self.render_template()


@dataclass(frozen=True, kw_only=True)
class HubPageVocabulary(LiveStateVocabulary):
    """
    The names the hub's and repository indexes' templates and scripts share.
    """

    progress_card_attribute: type[ProgressCardAttribute] = field(
        default=ProgressCardAttribute, init=False
    )
    """
    The attributes that mark what the script recounts and rewrites.
    """

    label_placeholder: type[LabelPlaceholder] = field(
        default=LabelPlaceholder, init=False
    )
    """
    The placeholders the script writes counts into.
    """

    progress_stage: type[ProgressStage] = field(default=ProgressStage, init=False)
    """
    The stages a card counts.
    """

    progress_card: type[ProgressCard] = field(default=ProgressCard, init=False)
    """
    The class whose CSS classes a card carries.
    """

    stage_share: type[StageShare] = field(default=StageShare, init=False)
    """
    The class whose decimal places a share is written with.
    """

    page_parameter: type[PageParameter] = field(default=PageParameter, init=False)
    """
    The query parameter a listing's page is asked for by.
    """

    set_aside_plan_attribute: type[SetAsidePlanAttribute] = field(
        default=SetAsidePlanAttribute, init=False
    )
    """
    The attributes that mark the plans set aside and the checkbox showing them.
    """

    pull_requests_per_page: int = field(
        default=MAXIMUM_PULL_REQUESTS_PER_PAGE, init=False
    )
    """
    How many pull requests a full page of a listing holds.
    """

    ranking_panel_attribute: type[RankingPanelAttribute] = field(
        default=RankingPanelAttribute, init=False
    )
    """
    The attributes that mark what the hub's ranking script reads and rewrites.
    """

    empty_queue: type[EmptyQueue] = field(default=EmptyQueue, init=False)
    """
    What is said of a day, or a ranking, without a task.
    """

    hub_tab: type[HubTab] = field(default=HubTab, init=False)
    """
    The hub's tabs.
    """

    ranking_address_parameter: type[RankingAddressParameter] = field(
        default=RankingAddressParameter, init=False
    )
    """
    The query parameters of the hub's address its ranking script sets.
    """

    ranking_storage_key: type[RankingStorageKey] = field(
        default=RankingStorageKey, init=False
    )
    """
    What the hub's ranking script keeps in the browser between visits.
    """

    day_queue_basis: type[DayQueueBasis] = field(default=DayQueueBasis, init=False)
    """
    What a day's queue picks its tasks by.
    """

    plan_time_attribute: type[PlanTimeAttribute] = field(
        default=PlanTimeAttribute, init=False
    )
    """
    The attribute marking the time the ranking was built, which the site's digest
    leaves out.
    """

    ranking_build_time_key: str = field(default="built_at", init=False)
    """
    The key the ranking's file holds :attr:`Recommendations.built_at` under.
    """

    local_build_attribute: type[LocalBuildAttribute] = field(
        default=LocalBuildAttribute, init=False
    )
    """
    The attributes of the build status the local server puts on every page.
    """


@dataclass(kw_only=True)
class LiveProgressPage(HasSiteAssets, TemplatePage, ABC):
    """
    A site page whose progress cards its script recounts from GitHub's live pull
    request states.
    """

    api_root: str = field(default=GitHubAddress.API, kw_only=True)
    """
    Where the page's script reads GitHub's REST API.
    """

    def render_template(self, **context: Any) -> str:
        """
        :meth:`TemplatePage.render_template`, also passing the recounting scripts and
        the :class:`HubPageVocabulary` they are written with.
        """
        return super().render_template(
            vocabulary=HubPageVocabulary(api_root=self.api_root),
            live_state_script_template=SiteTemplate.LIVE_STATE_SCRIPT.name,
            live_progress_script_template=SiteTemplate.LIVE_PROGRESS_SCRIPT.name,
            **context,
        )


@dataclass(kw_only=True)
class HubPage(LiveProgressPage):
    """
    The hub page: a card per registered repository, and the ranking of what to work on
    next.
    """

    site: SiteSummary
    """
    The whole site, whose repositories are listed in the order they should appear.
    """

    ranking_panel: RankingPanel
    """
    The ranking of what to work on next.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.HUB.name

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_template(
            site=self.site,
            repositories=self.site.repositories,
            site_assets=self.site_assets,
            ranking_panel=self.ranking_panel,
            ranking_script_template=SiteTemplate.RANKING_SCRIPT.name,
            copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
        )


@dataclass(kw_only=True)
class RepositoryIndexPage(LiveProgressPage):
    """
    One repository's index on the site: a card per published plan, and a banner naming
    every plan the build left out.
    """

    repository: RepositorySummary
    """
    The repository whose plans the page lists.
    """

    hub_url: str
    """
    The hub's address, linked back up to.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.REPOSITORY_INDEX.name

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_template(
            repository=self.repository,
            hub_url=self.hub_url,
            site_assets=self.site_assets,
        )
