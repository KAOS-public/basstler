#!/usr/bin/env python3
"""
Build the plan site from the registry's hub file: the hub, each repository's plans with
their pull requests' live state, and what to work on next, ranked by the registry's or
the default priority policy. What cannot be read is reported and left out. It writes::

    <site>/                          the hub, one card per repository
    <site>/<owner>/<repo>/           that repository's plans
    <site>/<owner>/<repo>/<plan>/    a plan's page
    <site>/copy/                     the command its address holds, to copy
    <site>/open/                     a link to the artifact its address names
    <site>/recommendations.json      the ranking the hub shows
    <site>/phone-widget.json         what a phone's widget shows of the ranking

Usage::

    python3 -m basstler.plan_site --registry <owner/repo> --output _site \\
        [--site-url <url>] [--remote-root <url or directory>] [--response-store <file>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from abc import ABC, abstractmethod
import dataclasses
from functools import cached_property
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from basstler.class_property import classproperty
from basstler.environment import GitHubActionsVariable

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubRestClient, ResponseStore
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    PullRequestSource,
)
from basstler.github.pull_request_state import LivePullRequests
from basstler.github.repository import GitHubAddress, Repository
from basstler.locations import PathEnumeration, ProjectLocation
from basstler.plan.dependencies import (
    DependencyResolver,
    PlanDirectory,
    RepositoryPlansReader,
)
from basstler.plan.exceptions import PlanValidationError
from basstler.plan.model import PlanDocument
from basstler.plan.model_scale import ModelChoiceScale, ModelScaleSetting
from basstler.plan.repository_rules import RepositoryRules
from basstler.plan.structure import Item, Plan
from basstler.plan.validation import PlanValidator
from basstler.plan.validation_configuration import ValidationConfiguration
from basstler.playbook.playbook import DefaultPlaybook
from basstler.plan_site.artifact_page import ArtifactPage
from basstler.plan_site.cards import PlanTimeAttribute
from basstler.plan_site.copy_page import CopyPage
from basstler.plan_site.exceptions import PlansCheckoutFailedError
from basstler.plan_site.hub import NotesBranch, PlanHub, SiteAddress
from basstler.plan_site.hub_page import (
    CountedItem,
    HubPage,
    PlanSummary,
    ProgressCard,
    RepositoryIndexPage,
    RepositorySummary,
    SiteStylesheet,
    SiteSummary,
    SkippedPage,
)
from basstler.plan_site.item_classifier import ItemClassifier
from basstler.plan_site.listed_repository_plans import ListedRepositoryPlans
from basstler.plan_site.plan_page import PlanPage, RenderedPlanPage
from basstler.plan_site.plan_page_header import PlanPageHeader
from basstler.plan_site.published_plan_pages import PublishedPlanPages
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.phone_widget import PhoneWidget, PhoneWidgetComposer
from basstler.plan_site.publication_scope import (
    PublicationScope,
    PublicRepositoriesOnly,
)
from basstler.plan_site.ranking_origin_reader import RankingOriginReader
from basstler.plan_site.recommendations import (
    Recommendations,
    RankingPanel,
    TaskEntryPoint,
)
from basstler.plan_site.site_assets import SiteAssets
from basstler.plan_site.unnamed_repositories import (
    HasUnnamedRepositories,
    UnnamedRepositoriesFilter,
)
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import (
    DefaultPriorityPolicy,
    PriorityPolicy,
)
from basstler.recommender.ranking_origin import RankingOrigin
from basstler.recommender.task_source import RepositoryWork
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_task import IssueTask, PlanItemTask, WorkTask
from basstler.regular_expression import (
    CharacterSet,
    MarkupElement,
    RegularExpression,
)
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import UTF_8, TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

DIGESTED_BUILD_TIME = datetime.min.replace(tzinfo=UTC)
"""
The build time every ranking is digested with, so builds at different times compare
equal; any fixed time serves.
"""


class SiteFile(PathEnumeration):
    """
    The files the site writes beside its pages.
    """

    PAGE = Path("index.html")
    """
    The page a directory serves, for the hub, every index and every plan alike.
    """

    ARTIFACT_PAGE = Path("open") / "index.html"
    """
    The :class:`~basstler.plan_site.artifact_page.ArtifactPage`, served at ``open/``.
    """

    COPY_PAGE = Path("copy") / "index.html"
    """
    The :class:`~basstler.plan_site.copy_page.CopyPage`, served at ``copy/``.
    """

    NO_JEKYLL = Path(".nojekyll")
    """
    The marker that stops GitHub Pages from running Jekyll over already-rendered HTML.
    """

    DIGEST = Path("site-digest.txt")
    """
    The site's :class:`SiteDigest`, which a deploy compares with the published one.
    """

    STYLESHEET = Path("site.css")
    """
    The one stylesheet every page links, at the site's root.
    """

    LOGO = Path(SiteTemplate.LOGO.name)
    """
    The logo every page shows, at the site's root.
    """

    RECOMMENDATIONS = Path("recommendations.json")
    """
    The ranking of what to work on next, as the hub reads it.
    """

    PHONE_WIDGET = Path("phone-widget.json")
    """
    The :class:`~basstler.plan_site.phone_widget.PhoneWidget`, small enough for a phone.
    """

    ITEM_RECORDS = Path("item-records.json")
    """
    A plan's :class:`~basstler.plan_site.item_records.PlanItemRecords`, beside its page,
    which the open page re-reads.
    """


@dataclass(frozen=True, kw_only=True)
class SiteDigest:
    """
    A fingerprint of a built site's pages: two builds have the same digest exactly when
    they publish the same files with the same content, apart from the build time.
    """

    site_directory: Path
    """
    The root directory the site was built into.
    """

    @classproperty
    def build_time_pattern(cls) -> re.Pattern[bytes]:
        """
        The element a plan page shows the build time in.

        >>> pattern = SiteDigest.build_time_pattern
        >>> pattern.search(b'<p><time data-refreshed-at="1">12:00</time></p>')[0]
        b'<time data-refreshed-at="1">12:00</time>'
        """
        any_other_attributes = CharacterSet.any_except(">").zero_or_more()
        return MarkupElement(
            "time",
            CharacterSet.any_except("<").zero_or_more(),
            attributes=RegularExpression.sequence(
                any_other_attributes, PlanTimeAttribute.REFRESHED, any_other_attributes
            ),
        ).compiled_for_bytes()

    @property
    def value(self) -> str:
        """
        The fingerprint, as a hexadecimal SHA-256, leaving out :attr:`SiteFile.DIGEST`.
        """
        digest = hashlib.sha256()
        for path in sorted(self.site_directory.rglob("*")):
            relative_path = path.relative_to(self.site_directory)
            if not path.is_file() or relative_path == SiteFile.DIGEST:
                continue
            digest.update(relative_path.as_posix().encode())
            digest.update(hashlib.sha256(self.content_of(path=path)).digest())
        return digest.hexdigest()

    @staticmethod
    def content_of(*, path: Path) -> bytes:
        """
        :param path: A built file.
        :return: Its content without the build time, so a build that changed nothing
            else has the published digest and skips the deploy.
        """
        content = SiteDigest.build_time_pattern.sub(b"", path.read_bytes())
        dated_model = {
            SiteFile.RECOMMENDATIONS.name: Recommendations,
            SiteFile.PHONE_WIDGET.name: PhoneWidget,
        }.get(path.name)
        if dated_model is None:
            return content
        dated = dated_model.from_json(data=json.loads(content))
        undated = dataclasses.replace(dated, built_at=DIGESTED_BUILD_TIME)
        return json.dumps(undated.to_json()).encode()

    def write(self) -> None:
        """
        Write :attr:`value` to the site's :attr:`SiteFile.DIGEST`.
        """
        TextFile(path=self.site_directory / SiteFile.DIGEST).write(
            text=f"{self.value}\n"
        )


# %% a plan as the notes branch stores it


@dataclass(kw_only=True)
class PlanSource:
    """
    One plan's manifest and roadmap, as read from its directory on the notes branch.
    """

    directory_name: str
    """
    The plan's directory name, which is also the path its page is published under.
    """

    manifest: dict[str, Any]
    """
    The parsed ``plan.yaml``, not yet validated.
    """

    roadmap_text: str
    """
    The plan's ``roadmap.md``, or an empty string if it has none.
    """

    @classmethod
    def from_directory(cls, *, directory: Path) -> PlanSource:
        """
        Read one plan's directory.

        :param directory: The directory holding the plan's manifest.
        :return: The plan's source.
        """
        roadmap = directory / PlanDocument.ROADMAP
        return cls(
            directory_name=directory.name,
            manifest=yaml.safe_load(
                TextFile(path=directory / PlanDocument.MANIFEST).read()
            ),
            roadmap_text=TextFile(path=roadmap).read() if roadmap.exists() else "",
        )

    @classmethod
    def every_plan_in(cls, *, plans_directory: Path) -> list[PlanSource]:
        """
        Read every plan under a ``plans`` directory, in directory-name order.

        :param plans_directory: The directory holding one subdirectory per plan.
        :return: Each subdirectory that carries a manifest.
        """
        return [
            cls.from_directory(directory=manifest.parent)
            for manifest in sorted(plans_directory.glob(f"*/{PlanDocument.MANIFEST}"))
        ]


# %% the site


@dataclass(kw_only=True)
class PublishedPlan:
    """
    One plan rendered to its page, with the entry the index lists it under.
    """

    page: RenderedPlanPage
    """
    The plan's rendered page.
    """

    summary: PlanSummary
    """
    The plan's card on its repository's index.
    """

    dependencies: DependencyResolver
    """
    The plan with its dependencies resolved, every item holding the live state the
    page shows.
    """

    directory_name: str
    """
    The plan's directory on the notes branch, which its page is published under.
    """


@dataclass(kw_only=True)
class SiteSection[SectionCard: ProgressCard](ABC):
    """
    One part of the site: the pages it writes under the site's root, and the card that
    stands for it on the page above: a repository's on the hub, or the whole site's.
    """

    address: SiteAddress
    """
    The address the whole site is served from, which every link is built on.
    """

    pull_request_source: PullRequestSource
    """
    Where the live pull request state comes from.
    """

    built_at: datetime = field(default_factory=lambda: datetime.now(UTC), kw_only=True)
    """
    When the site is built, which every plan page shows as its last refresh.
    """

    @property
    def site_assets(self) -> SiteAssets:
        """
        Where the site serves the stylesheet and logo every page links.
        """
        return SiteAssets(
            stylesheet_url=f"{self.address.hub_url}{SiteFile.STYLESHEET.as_posix()}",
            logo_url=f"{self.address.hub_url}{SiteFile.LOGO.as_posix()}",
        )

    @abstractmethod
    def build(self, *, output: Path) -> SectionCard:
        """
        Render this part of the site.

        :param output: The site's root directory.
        :return: The card summing this part up.
        """

    @staticmethod
    def write_page(*, directory: Path, html: str) -> None:
        """
        :param directory: The directory the page is served from.
        :param html: The page's rendered HTML, whose characters UTF-8 cannot hold, such
            as half of an emoji, are written as question marks.
        """
        directory.mkdir(parents=True, exist_ok=True)
        writable_html = html.encode(UTF_8, errors="replace").decode(UTF_8)
        TextFile(path=directory / SiteFile.PAGE).write(text=writable_html)


@dataclass(kw_only=True)
class RepositorySite(SiteSection[RepositorySummary], HasUnnamedRepositories):
    """
    One repository's plans: their pages plus the index linking them.
    """

    notes: NotesBranch
    """
    The repository's notes branch, which holds and dates its plans.
    """

    other_repositories: RepositoryPlansReader | None = field(default=None, kw_only=True)
    """
    The plans of the other repositories an entry may name, or ``None`` when no other
    repository's plans can be read.
    """

    plans_directory: Path = field(init=False)
    """
    The notes branch's ``plans`` directory, checked out with one subdirectory per plan.
    """

    plan_directory: PlanDirectory = field(init=False)
    """
    The same plans, as the ``<plan-id>/<item-id>`` entries of any one of them resolve
    against.
    """

    repository_rules: RepositoryRules = field(init=False)
    """
    The rules every plan of the repository follows, as its notes branch holds them.
    """

    builder_login: str | None = field(default=None, kw_only=True)
    """
    The GitHub login of the person building the site, ``None`` when it is unknown.
    """

    model_scale: ModelChoiceScale = field(init=False)
    """
    The builder's own scale for the models plan items are recommended on; the notes
    branch's default when the builder picked none or is unknown.
    """

    published_plans: dict[str, PublishedPlan] = field(init=False, default_factory=dict)
    """
    Each plan :meth:`build` rendered, by its id.
    """

    def __post_init__(self) -> None:
        """
        Check the plans out of the notes branch and load them, the repository's rules
        and the builder's model scale.
        """
        self.plans_directory = self.notes.check_out_plans()
        self.plan_directory = PlanDirectory(
            directory=self.plans_directory,
            repository=self.notes.repository,
            other_repositories=self.other_repositories,
        )
        self.repository_rules = RepositoryRules.from_file(
            path=self.plans_directory / ProjectLocation.PLAN_RULES.name
        )
        self.model_scale = ModelScaleSetting.from_plans_directory(
            plans_directory=self.plans_directory, login=self.builder_login
        ).scale

    def plan_url(self, *, directory_name: str) -> str:
        """
        :param directory_name: The plan's directory name.
        :return: The address its page is served from.
        """
        return self.address.plan_url(
            repository=self.notes.repository, plan_identifier=directory_name
        )

    def build(self, *, output: Path) -> RepositorySummary:
        """
        Render this repository's index and plans into the site.

        :param output: The site's root directory.
        :return: The repository's card on the hub, naming every plan left out.
        """
        sources = PlanSource.every_plan_in(plans_directory=self.plans_directory)
        skipped = {
            source.directory_name: page
            for source in sources
            if (page := self.skipped_page_of(source=source)) is not None
        }
        published = {
            source.directory_name: self.publish(source=source)
            for source in sources
            if source.directory_name not in skipped
        }
        self.published_plans = {
            plan.dependencies.plan.id: plan for plan in published.values()
        }
        repository_directory = output / str(self.notes.repository)
        for directory_name, plan in published.items():
            self.write_page(
                directory=repository_directory / directory_name, html=plan.page.html
            )
            TextFile(
                path=repository_directory / directory_name / SiteFile.ITEM_RECORDS
            ).write(text=json.dumps(plan.page.item_records.to_json()))
        repository = RepositorySummary.over_plans(
            name=str(self.notes.repository),
            index_url=self.address.repository_url(repository=self.notes.repository),
            plans=[plan.summary for plan in published.values()],
            skipped_plans=list(skipped.values()),
        )
        index = RepositoryIndexPage(
            repository=repository,
            hub_url=self.address.hub_url,
            site_assets=self.site_assets,
            api_root=self.address.api_root,
        )
        self.write_page(directory=repository_directory, html=index.render())
        return repository

    def skipped_page_of(self, *, source: PlanSource) -> SkippedPage | None:
        """
        :param source: The plan to check.
        :return: Why it is left out of the site, logging it, or ``None`` when its
            manifest passes validation, or fails it only where an item shows a blocker,
            which is logged too.
        """
        site_path = f"{self.notes.repository}/{source.directory_name}"
        problems = PlanValidator(
            manifest=source.manifest,
            plan_directory=self.plan_directory,
            configuration=ValidationConfiguration.from_playbook(
                playbook=DefaultPlaybook()
            ),
        ).problems
        for problem in problems:
            if problem.item_blocker is not None:
                logger.warning(f"{site_path}: {problem.item_blocker}")
        problems = [problem for problem in problems if problem.item_blocker is None]
        if not problems:
            return None
        page = SkippedPage(
            repository=self.notes.repository,
            plan_id=source.directory_name,
            reason=PlanValidationError(problems=problems).error_message(),
        )
        logger.warning(f"{page.site_path} is not published: {page.reason}")
        return page

    def publish(self, *, source: PlanSource) -> PublishedPlan:
        """
        Render one valid plan.

        :param source: The plan to render.
        :return: Its page and its index entry.
        """
        plan = Plan.from_mapping(data=source.manifest)
        dependencies = DependencyResolver(plan=plan, plan_directory=self.plan_directory)
        live_pull_requests = self.pull_request_source.live_pull_requests_of(
            references=dependencies.pull_request_references
        )
        self.report_unread_repositories(
            directory_name=source.directory_name, live_pull_requests=live_pull_requests
        )
        renderer = self.plan_page_of(
            source=source, plan=plan, live_pull_requests=live_pull_requests
        )
        return PublishedPlan(
            page=renderer.render(),
            summary=self.plan_summary_of(
                plan=plan, directory_name=source.directory_name
            ),
            dependencies=renderer.dependencies,
            directory_name=source.directory_name,
        )

    def report_unread_repositories(
        self, *, directory_name: str, live_pull_requests: LivePullRequests
    ) -> None:
        """
        Log a warning for each repository that could not be read.

        :param directory_name: The directory name of the plan naming them.
        :param live_pull_requests: What was read of the repositories the plan names.
        """
        for repository, failure in live_pull_requests.read_failures.items():
            logger.warning(
                f"{self.notes.repository}/{directory_name}: "
                f"{ItemClassifier.access_warning_of(repository=repository, refusal=failure)}"
            )

    def plan_page_of(
        self, *, source: PlanSource, plan: Plan, live_pull_requests: LivePullRequests
    ) -> PlanPage:
        """
        :param source: The plan as its directory holds it.
        :param plan: The same plan, parsed.
        :param live_pull_requests: What was read of the repositories it names.
        :return: The plan's page, not yet rendered.
        """
        return PlanPage(
            site_assets=self.site_assets,
            api_root=self.address.api_root,
            plan=plan,
            roadmap_text=source.roadmap_text,
            repository_rules=self.repository_rules,
            model_scale=self.model_scale,
            live_pull_requests=live_pull_requests,
            header=self.header_of(plan=plan, directory_name=source.directory_name),
            plan_directory=self.plan_directory,
            published_plan_pages=PublishedPlanPages(
                site_address=self.address, notes_repository=self.notes.repository
            ),
            item_records_url=self.address.plan_file_url(
                repository=self.notes.repository,
                plan_identifier=source.directory_name,
                file=SiteFile.ITEM_RECORDS,
            ),
            unnamed_repositories=self.unnamed_repositories,
        )

    def header_of(self, *, plan: Plan, directory_name: str) -> PlanPageHeader:
        """
        :param plan: A plan of the repository.
        :param directory_name: The plan's directory name.
        :return: The links and dates the top of its page shows.
        """
        return PlanPageHeader(
            tracking_url=self.tracking_url_of(plan=plan),
            hub_url=self.address.hub_url,
            index_url=self.address.repository_url(repository=self.notes.repository),
            history=self.notes.history_of(plan_directory_name=directory_name),
            built_at=self.built_at,
        )

    def plan_summary_of(self, *, plan: Plan, directory_name: str) -> PlanSummary:
        """
        :param plan: A plan whose page was rendered, so its items hold their live state.
        :param directory_name: The plan's directory name.
        :return: The plan's card on the repository's index.
        """
        return PlanSummary(
            id=plan.id,
            title=plan.title,
            description=plan.description,
            page_url=self.plan_url(directory_name=directory_name),
            counted_items=CountedItem.from_plan(plan=plan),
            set_aside=plan.set_aside,
        )

    @property
    def repositories_named_by_plans(self) -> frozenset[Repository]:
        """
        Each repository that a readable plan, or an item of one, is on.
        """
        manifests = self.plans_directory.glob(f"*/{PlanDocument.MANIFEST}")
        plans = (
            self.plan_directory.plan(plan_id=manifest.parent.name)
            for manifest in manifests
        )
        return frozenset(
            repository
            for plan in plans
            if plan is not None
            for repository in (
                Repository.parse(text=plan.default_repository),
                *(plan.repository_of(item=item) for item in plan.items),
            )
        )

    def work_for(self, *, owner: GitHubAccount | None) -> RepositoryWork:
        """
        :param owner: The account the work is ranked for, ``None`` when it is unknown.
        :return: What the repository holds to work on: the plans :meth:`build`
            rendered and its open issues.
        """
        return RepositoryWork(
            repository=self.notes.repository,
            plans=tuple(plan.dependencies for plan in self.published_plans.values()),
            open_issues=tuple(
                self.pull_request_source.open_issues(repository=self.notes.repository)
            ),
            owner=owner,
            locate_item_card=lambda plan, item: self.item_url_of(plan=plan, item=item),
        )

    def item_url_of(self, *, plan: Plan, item: Item) -> str:
        """
        :param plan: A plan :meth:`build` rendered.
        :param item: An item of it.
        :return: The address of the item's card on the plan's page.
        """
        return self.address.item_url(
            repository=self.notes.repository,
            plan_identifier=self.published_plans[plan.id].directory_name,
            item_identifier=item.identifier,
        )

    def entry_point_of(self, *, task: PlanItemTask) -> TaskEntryPoint:
        """
        :param task: A task on an item of a plan :meth:`build` rendered.
        :return: The item's card on that plan's page, and what starts or resolves it.
        """
        page = self.published_plans[task.plan.id].page
        return TaskEntryPoint.on_item_card(
            task=task,
            card=page.cards_by_identifier[task.item.identifier],
            card_url=self.item_url_of(plan=task.plan, item=task.item),
        )

    def tracking_url_of(self, *, plan: Plan) -> str | None:
        """
        :param plan: The plan whose tracking issue to link.
        :return: The tracking issue's page, or ``None`` if the plan has none.
        """
        if plan.tracking_issue is None:
            return None
        return self.pull_request_source.issue_url(
            repository=Repository.parse(text=plan.default_repository),
            number=plan.tracking_issue,
        )


@dataclass(kw_only=True)
class HubSite(SiteSection[SiteSummary], HasUnnamedRepositories):
    """
    The whole site: the hub page over every repository the hub file lists.
    """

    hub: PlanHub
    """
    The hub file, naming the repositories to publish.
    """

    publication_scope: PublicationScope
    """
    Which of the listed repositories the site may publish.
    """

    remote_root: str = GitHubAddress.WEB.value
    """
    Where the listed repositories are fetched from, as
    :meth:`Repository.clone_url_under` takes it.
    """

    priority_policy: PriorityPolicy
    """
    The policy what to work on next is ranked by.
    """

    built_repositories: dict[Repository, RepositorySite] = field(
        init=False, default_factory=dict
    )
    """
    Each repository whose plans :meth:`build` rendered.
    """

    @cached_property
    def builder(self) -> GitHubAccount | None:
        """
        The person the site is built for: the account it reads GitHub with, else, in
        GitHub Actions, the person owning the repository it is published from.
        """
        account = self.pull_request_source.account()
        owner = GitHubActionsVariable.REPOSITORY_OWNER.read()
        if account is None and owner and GitHubActionsVariable.ACTIONS.is_true():
            account = self.pull_request_source.personal_account(login=owner)
        if account is None:
            logger.warning(
                "no issue counts as assigned to you: whom the site is for is unknown"
            )
        return account

    def build(self, *, output: Path) -> SiteSummary:
        """
        Render every repository the site may publish, the ranking, the hub and the files
        beside them, then the site's digest.

        :param output: The directory to write the site into.
        :return: The site's summary, holding each of those repositories' cards in the
            hub file's order.
        """
        with UnnamedRepositoriesFilter(unnamed_repositories=self.unnamed_repositories):
            summary = SiteSummary.over_repositories(
                repositories=self.build_repositories(output=output)
            )
            recommendations = self.write_recommendations(
                output=output, left_out=summary.skipped_pages
            )
        summary = replace(
            summary,
            number_of_unnamed_repositories=len(self.unnamed_repositories.withheld),
        )
        if summary.unnamed_repositories_notice is not None:
            logger.warning(summary.unnamed_repositories_notice)
        self.write_hub_page(
            summary=summary, recommendations=recommendations, output=output
        )
        self.write_shared_files(output=output)
        SiteDigest(site_directory=output).write()
        return summary

    def build_repositories(self, *, output: Path) -> list[RepositorySummary]:
        """
        Render the plans of every repository the site may publish, each resolving its
        entries against all of them.

        :param output: The site's root directory.
        :return: Each repository's card, in the hub file's order.
        """
        with tempfile.TemporaryDirectory() as scratch:
            prepared = self.prepare_repositories(
                repositories=self.select_listed_repositories(), scratch=Path(scratch)
            )
            self.leave_unnamed_what_plans_name(
                sites=[site for site in prepared if isinstance(site, RepositorySite)]
            )
            return [
                self.build_repository(site=site, output=output)
                if isinstance(site, RepositorySite)
                else site
                for site in prepared
            ]

    def select_listed_repositories(self) -> tuple[Repository, ...]:
        """
        Note the listed repositories the site may not publish as not to be named, and
        those whose visibility was not read as withheld.

        :return: The listed repositories the site publishes.
        """
        listed = self.hub.listed_repositories
        selection = self.publication_scope.select(repositories=listed)
        self.unnamed_repositories.repositories.update(
            set(listed).difference(selection.published_repositories)
        )
        self.unnamed_repositories.withhold(named=selection.unreadable_repositories)
        return selection.published_repositories

    def leave_unnamed_what_plans_name(self, *, sites: list[RepositorySite]) -> None:
        """
        Note the repositories the plans are on that the site may not publish as not to
        be named.

        :param sites: Every repository whose plans the site publishes.
        """
        known = self.unnamed_repositories.repositories.union(
            site.notes.repository for site in sites
        )
        named = {
            repository
            for site in sites
            for repository in site.repositories_named_by_plans
        } - known
        selection = self.publication_scope.select(repositories=tuple(named))
        self.unnamed_repositories.repositories.update(
            named.difference(selection.published_repositories)
        )

    def prepare_repositories(
        self, *, repositories: tuple[Repository, ...], scratch: Path
    ) -> list[RepositorySite | RepositorySummary]:
        """
        :param repositories: The repositories to publish.
        :param scratch: A directory to fetch their notes into.
        :return: What :meth:`prepare_repository` gives for each.
        """
        listed = ListedRepositoryPlans()
        return [
            self.prepare_repository(
                repository=repository, scratch=scratch / str(position), listed=listed
            )
            for position, repository in enumerate(repositories)
        ]

    def write_hub_page(
        self, *, summary: SiteSummary, recommendations: Recommendations, output: Path
    ) -> None:
        """
        :param summary: The site's summary.
        :param recommendations: The ranking of what to work on next.
        :param output: The site's root directory.
        """
        self.write_page(
            directory=output,
            html=HubPage(
                site=summary,
                site_assets=self.site_assets,
                api_root=self.address.api_root,
                ranking_panel=RankingPanel(
                    recommendations=recommendations,
                    file_url=self.recommendations_url,
                ),
            ).render(),
        )

    def write_shared_files(self, *, output: Path) -> None:
        """
        Write what is the same whatever the repositories hold: the pages showing what
        their address holds, the stylesheet, the logo and the marker for GitHub Pages.

        :param output: The site's root directory.
        """
        for file, page in (
            (SiteFile.COPY_PAGE, CopyPage),
            (SiteFile.ARTIFACT_PAGE, ArtifactPage),
        ):
            self.write_page(
                directory=(output / file).parent,
                html=page(
                    site_assets=self.site_assets, hub_url=self.address.hub_url
                ).render(),
            )
        TextFile(path=output / SiteFile.STYLESHEET).write(
            text=SiteStylesheet().render()
        )
        TextFile(path=output / SiteFile.LOGO).write(
            text=TextFile(path=SiteTemplate.LOGO).read()
        )
        (output / SiteFile.NO_JEKYLL).touch()

    def prepare_repository(
        self, *, repository: Repository, scratch: Path, listed: ListedRepositoryPlans
    ) -> RepositorySite | RepositorySummary:
        """
        Fetch one repository's notes and check its plans out, listing them in *listed*.

        :param repository: The repository to publish.
        :param scratch: A directory of its own to fetch the notes into.
        :param listed: The plans of every repository prepared, which its plans'
            entries resolve against.
        :return: The repository's site, or its card when its notes cannot be read.
        """
        notes = NotesBranch.fetch(
            repository=repository,
            branch=self.hub.notes_branch,
            remote_root=self.remote_root,
            scratch=scratch,
        )
        if notes is None:
            return RepositorySummary.left_out(
                name=str(repository), reason=f"cannot fetch {self.hub.notes_branch}"
            )
        try:
            site = self.site_over(notes=notes, listed=listed)
        except PlansCheckoutFailedError as failure:
            logger.warning(failure.error_message())
            return RepositorySummary.left_out(
                name=str(repository),
                reason=f"cannot check out its plans: {failure.error_output}",
            )
        listed.add(repository=repository, plans=site.plan_directory)
        return site

    def site_over(
        self, *, notes: NotesBranch, listed: ListedRepositoryPlans
    ) -> RepositorySite:
        """
        :param notes: A repository's fetched notes.
        :param listed: The plans its plans' entries resolve against.
        :return: The repository's part of this site.
        :raises PlansCheckoutFailedError: If its plans cannot be written out.
        """
        return RepositorySite(
            address=replace(
                self.address, listed_repositories=self.hub.listed_repositories
            ),
            pull_request_source=self.pull_request_source,
            notes=notes,
            built_at=self.built_at,
            builder_login=None if self.builder is None else self.builder.login,
            other_repositories=listed,
            unnamed_repositories=self.unnamed_repositories,
        )

    def build_repository(
        self, *, site: RepositorySite, output: Path
    ) -> RepositorySummary:
        """
        :param site: A prepared repository.
        :param output: The site's root directory.
        :return: The repository's card.
        """
        summary = site.build(output=output)
        self.built_repositories[site.notes.repository] = site
        return summary

    @staticmethod
    def read_priority_policy(
        *, registry: Repository, remote_root: str = GitHubAddress.WEB
    ) -> PriorityPolicy:
        """
        :param registry: The repository whose notes hold the hub file.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
        :return: The policy the registry's notes hold, else the default one.
        """
        policy_text = NotesBranch.read_registry_file(
            registry=registry,
            path=RecommenderProjectLocation.PRIORITY_POLICY,
            remote_root=remote_root,
        )
        if policy_text is None:
            return DefaultPriorityPolicy.read_shipped()
        return PriorityPolicy.from_yaml(text=policy_text)

    @property
    def recommendations_url(self) -> str:
        """
        The address of the file holding the ranking of what to work on next.
        """
        return f"{self.address.hub_url}{SiteFile.RECOMMENDATIONS.as_posix()}"

    def write_recommendations(
        self, *, output: Path, left_out: list[SkippedPage]
    ) -> Recommendations:
        """
        Write the ranking as :attr:`SiteFile.RECOMMENDATIONS`, and what a phone's widget
        shows of it as :attr:`SiteFile.PHONE_WIDGET`.

        :param output: The site's root directory.
        :param left_out: The repositories and plans the site does not publish.
        :return: The ranking as written.
        """
        recommendations = self.ranking_without(left_out=left_out)
        phone_widget = PhoneWidgetComposer(address=self.address).compose(
            recommendations=recommendations
        )
        output.mkdir(parents=True, exist_ok=True)
        for file, content in (
            (SiteFile.RECOMMENDATIONS, recommendations),
            (SiteFile.PHONE_WIDGET, phone_widget),
        ):
            TextFile(path=output / file).write(
                text=f"{json.dumps(content.to_json(), indent=2)}\n"
            )
        return recommendations

    def ranking_without(self, *, left_out: list[SkippedPage]) -> Recommendations:
        """
        :param left_out: The repositories and plans the site does not publish.
        :return: The ranking of what the built repositories hold to work on.
        """
        repositories = self.repositories_to_rank
        ranked_work = WorkRanker(policy=self.priority_policy).rank(
            repositories=repositories
        )
        origin = RankingOriginReader(
            pull_request_source=self.pull_request_source,
            repositories=repositories,
            left_out=tuple(left_out),
            waiting=ranked_work.waiting,
        ).read()
        return replace(
            Recommendations.from_ranked_work(
                ranked_work=ranked_work,
                locate_entry_point=lambda task: self.entry_point_of(task=task),
                policy=self.priority_policy,
                built_at=self.built_at,
            ),
            origin=self.without_unnamed_repositories(origin=origin),
        )

    def without_unnamed_repositories(self, *, origin: RankingOrigin) -> RankingOrigin:
        """
        :param origin: A ranking's origin.
        :return: The same without what it says was not read of a repository that may not
            be named, which is counted instead.
        """
        return replace(
            origin,
            unread=tuple(
                work
                for work in origin.unread
                if not self.unnamed_repositories.withhold(named=(work.repository,))
            ),
        )

    @property
    def repositories_to_rank(self) -> tuple[RepositoryWork, ...]:
        """
        What each of :attr:`built_repositories` holds to work on.
        """
        return tuple(
            site.work_for(owner=self.builder)
            for site in self.built_repositories.values()
        )

    def entry_point_of(self, *, task: WorkTask) -> TaskEntryPoint:
        """
        :param task: A task drawn from a repository :meth:`build` rendered.
        :return: Where the owner takes it up: its item's card and what the card
            offers, or its issue.
        """
        match task:
            case PlanItemTask():
                return self.built_repositories[task.repository].entry_point_of(
                    task=task
                )
            case IssueTask():
                return TaskEntryPoint(page_url=task.issue.url)


def main() -> int:
    """
    Parse arguments and build the site. See the module docstring for the CLI contract.
    """
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--registry", required=True, help="The repository whose notes hold the hub file"
    )
    parser.add_argument(
        "--output", required=True, type=Path, help="The directory to write the site to"
    )
    parser.add_argument(
        "--site-url", default=None, help="The site's address, if not the hub file's"
    )
    parser.add_argument(
        "--remote-root",
        default=GitHubAddress.WEB.value,
        help="Where repositories are fetched from, as <root>/<owner>/<repo>.git",
    )
    parser.add_argument(
        "--response-store",
        type=Path,
        default=None,
        help="The file keeping GitHub's answers between builds",
    )
    arguments = parser.parse_args()
    response_store = (
        None
        if arguments.response_store is None
        else ResponseStore.from_file(file=arguments.response_store)
    )

    hub = PlanHub.from_registry(
        registry=Repository.parse(text=arguments.registry),
        remote_root=arguments.remote_root,
    )
    if hub is None:
        logger.error(f"{arguments.registry} has no hub file on its notes branch.")
        return 1
    site_url = arguments.site_url or hub.site_url
    if not site_url:
        logger.error("The hub file names no site_url; pass --site-url.")
        return 1
    priority_policy = HubSite.read_priority_policy(
        registry=Repository.parse(text=arguments.registry),
        remote_root=arguments.remote_root,
    )
    site = HubSite(
        address=SiteAddress(site_url=site_url),
        pull_request_source=GitHubPullRequestSource(
            client=GitHubRestClient(response_store=response_store),
            reads_mergeable_states=True,
            reads_changed_line_counts=True,
            reads_review_threads=True,
        ),
        hub=hub,
        publication_scope=PublicRepositoriesOnly(),
        remote_root=arguments.remote_root,
        priority_policy=priority_policy,
    )
    summary = site.build(output=arguments.output)
    logger.info(f"published {summary.progress_label} to {arguments.output}")
    if response_store is not None:
        response_store.write_to(file=arguments.response_store)
        logger.info(
            f"{len(response_store.unchanged_reads)} GitHub reads were answered as "
            f"unchanged; {len(response_store.responses)} answers kept"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
