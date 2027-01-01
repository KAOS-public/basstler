#!/usr/bin/env python3
"""
Build the plan site from the registry's hub file: the hub, each repository's plans with
their pull requests' live state, and what to work on next ranked by the registry's
priority policy, if any. What cannot be read is reported and left out. It writes::

    <site>/                          the hub, one card per repository
    <site>/<owner>/<repo>/           that repository's plans
    <site>/<owner>/<repo>/<plan>/    a plan's page
    <site>/recommendations.json      the ranking the hub shows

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
from collections.abc import Iterator
import dataclasses
from functools import cached_property
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from typing import Any

import yaml

from basstler.class_property import classproperty

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubRestClient, ResponseStore
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    PullRequestSource,
)
from basstler.github.repository import (
    GitHubAddress,
    PullRequestReference,
    Repository,
)
from basstler.locations import PathEnumeration, ProjectLocation
from basstler.plan.dependencies import (
    DependencyResolver,
    PlanDirectory,
    PlanReference,
    RepositoryPlansReader,
)
from basstler.plan.exceptions import PlanValidationError
from basstler.plan.model import PlanDocument
from basstler.plan.model_scale import ModelChoiceScale, ModelScaleSetting
from basstler.plan.repository_rules import RepositoryRules
from basstler.plan.structure import Item, Plan
from basstler.plan.validation import PlanValidator
from basstler.plan.validation_configuration import ValidationConfiguration
from basstler.plan_site.build_progress import BuildStep, ProgressTeller
from basstler.playbook.playbook import DefaultPlaybook
from basstler.plan_site.cards import PlanTimeAttribute
from basstler.plan_site.exceptions import PlansCheckoutFailedError
from basstler.plan_site.hub import NotesBranch, PlanHistory, PlanHub, SiteAddress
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
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_day_panel import PrivateDayPanel
from basstler.plan_site.publication_scope import (
    PublicationScope,
    PublicRepositoriesOnly,
)
from basstler.plan_site.recommendations import (
    RankingPanel,
    Recommendations,
    TaskEntryPoint,
)
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.task_source import RepositoryWork
from basstler.recommender.work_ranker import WorkRanker
from basstler.recommender.work_task import IssueTask, PlanItemTask, WorkTask
from basstler.regular_expression import (
    CharacterSet,
    MarkupElement,
    RegularExpression,
)
from basstler.simultaneous_calls import SimultaneousCalls
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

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

    RECOMMENDATIONS = Path("recommendations.json")
    """
    The ranking of what to work on next, as the hub reads it.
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
        if path.name != SiteFile.RECOMMENDATIONS.name:
            return content
        ranking = Recommendations.from_json(data=json.loads(content))
        undated = dataclasses.replace(ranking, built_at=DIGESTED_BUILD_TIME)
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

    progress: ProgressTeller = field(default_factory=ProgressTeller, kw_only=True)
    """
    What tells how far the build is.
    """

    @property
    def stylesheet_url(self) -> str:
        """
        The address of the site's one stylesheet, which every page links.
        """
        return f"{self.address.hub_url}{SiteFile.STYLESHEET.as_posix()}"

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
        :param html: The page's rendered HTML.
        """
        directory.mkdir(parents=True, exist_ok=True)
        TextFile(path=directory / SiteFile.PAGE).write(text=html)


@dataclass(kw_only=True)
class RepositorySite(SiteSection[RepositorySummary]):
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

    @cached_property
    def plan_sources(self) -> list[PlanSource]:
        """
        Each plan of the repository as its notes branch holds it.
        """
        return PlanSource.every_plan_in(plans_directory=self.plans_directory)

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
        skipped = self.skipped_pages
        self.progress.advance(count=len(skipped))
        published = {
            source.directory_name: self.publish(source=source)
            for source in self.plan_sources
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
            stylesheet_url=self.stylesheet_url,
            api_root=self.address.api_root,
        )
        self.write_page(directory=repository_directory, html=index.render())
        return repository

    @cached_property
    def skipped_pages(self) -> dict[str, SkippedPage]:
        """
        Why each plan left out of the site is, by its directory name.
        """
        return {
            source.directory_name: page
            for source in self.plan_sources
            if (page := self.skipped_page_of(source=source)) is not None
        }

    @cached_property
    def plan_by_directory_name(self) -> dict[str, Plan]:
        """
        Each plan that gets a page.
        """
        return {
            source.directory_name: Plan.from_mapping(data=source.manifest)
            for source in self.plan_sources
            if source.directory_name not in self.skipped_pages
        }

    @property
    def pull_request_references(self) -> Iterator[PullRequestReference]:
        """
        The pull requests the pages show, one of two plans twice.
        """
        for plan in self.plan_by_directory_name.values():
            yield from DependencyResolver(
                plan=plan, plan_directory=self.plan_directory
            ).pull_request_references

    @cached_property
    def tracking_url_by_directory_name(self) -> dict[str, str | None]:
        """
        The page of each plan's tracking issue, ``None`` without one.
        """
        plans = self.plan_by_directory_name
        # Read first, so that what cannot be read is reported once.
        for repository_name in {plan.default_repository for plan in plans.values()}:
            self.pull_request_source.read_failure_of(
                repository=Repository.parse(text=repository_name)
            )
        urls = SimultaneousCalls().answers(
            call=lambda plan: self.tracking_url_of(plan=plan), items=plans.values()
        )
        return dict(zip(plans, urls, strict=True))

    @cached_property
    def history_by_directory_name(self) -> dict[str, PlanHistory | None]:
        """
        When the notes branch first and last changed each plan that gets a page.
        """
        names = tuple(self.plan_by_directory_name)
        histories = SimultaneousCalls().answers(
            call=lambda name: self.notes.history_of(plan_directory_name=name),
            items=names,
        )
        return dict(zip(names, histories, strict=True))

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
            site_path=site_path,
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
        plan = self.plan_by_directory_name[source.directory_name]
        dependencies = DependencyResolver(plan=plan, plan_directory=self.plan_directory)
        live_pull_requests = self.pull_request_source.live_pull_requests_of(
            references=dependencies.pull_request_references
        )
        for repository, failure in live_pull_requests.read_failures.items():
            logger.warning(
                f"{self.notes.repository}/{source.directory_name}: "
                f"{ItemClassifier.access_warning_of(repository=repository, refusal=failure)}"
            )
        renderer = PlanPage(
            stylesheet_url=self.stylesheet_url,
            api_root=self.address.api_root,
            plan=plan,
            roadmap_text=source.roadmap_text,
            repository_rules=self.repository_rules,
            model_scale=self.model_scale,
            live_pull_requests=live_pull_requests,
            header=PlanPageHeader(
                tracking_url=self.tracking_url_by_directory_name[source.directory_name],
                hub_url=self.address.hub_url,
                index_url=self.address.repository_url(repository=self.notes.repository),
                history=self.history_by_directory_name[source.directory_name],
                built_at=self.built_at,
            ),
            plan_directory=self.plan_directory,
            published_plan_pages=PublishedPlanPages(
                site_address=self.address, notes_repository=self.notes.repository
            ),
            item_records_url=self.address.plan_file_url(
                repository=self.notes.repository,
                plan_identifier=source.directory_name,
                file=SiteFile.ITEM_RECORDS,
            ),
        )
        page = renderer.render()
        self.progress.advance()
        summary = PlanSummary(
            id=plan.id,
            title=plan.title,
            description=plan.description,
            page_url=self.plan_url(directory_name=source.directory_name),
            counted_items=CountedItem.from_plan(plan=plan),
            set_aside=plan.set_aside,
        )
        return PublishedPlan(
            page=page,
            summary=summary,
            dependencies=renderer.dependencies,
            directory_name=source.directory_name,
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

    @property
    def plan_by_reference(self) -> dict[PlanReference, Plan]:
        """
        Each plan :meth:`build` rendered, by what names it.
        """
        return {
            PlanReference(
                notes_repository=self.notes.repository, plan_id=plan.directory_name
            ): plan.dependencies.plan
            for plan in self.published_plans.values()
        }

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
class HubSite(SiteSection[SiteSummary]):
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

    priority_policy: PriorityPolicy | None = None
    """
    The policy what to work on next is ranked by, ``None`` to publish no ranking.
    """

    built_repositories: dict[Repository, RepositorySite] = field(
        init=False, default_factory=dict
    )
    """
    Each repository whose plans :meth:`build` rendered.
    """

    hub_page: HubPage = field(init=False)
    """
    The hub page :meth:`build` rendered.
    """

    @cached_property
    def builder_login(self) -> str | None:
        """
        The login of the account the site is read from GitHub with, ``None`` when it is
        unknown.
        """
        account = self.pull_request_source.account()
        return None if account is None else account.login

    def build(self, *, output: Path) -> SiteSummary:
        """
        Render every repository, then the ranking of what to work on next when
        :attr:`priority_policy` is given, the hub linking them and the stylesheet every
        page links, then the site's digest.

        :param output: The directory to write the site into.
        :return: The site's summary, holding every repository's card in the hub file's
            order.
        """
        with tempfile.TemporaryDirectory() as scratch:
            listed = ListedRepositoryPlans()
            self.progress.begin(
                step=BuildStep.FETCH_PLANS,
                total_count=len(self.hub.listed_repositories),
            )
            prepared = [
                self.prepare_repository(
                    repository=repository,
                    scratch=Path(scratch) / str(position),
                    listed=listed,
                )
                for position, repository in enumerate(self.hub.listed_repositories)
            ]
            sites = [site for site in prepared if isinstance(site, RepositorySite)]
            references = tuple(
                dict.fromkeys(
                    chain.from_iterable(site.pull_request_references for site in sites)
                )
            )
            self.progress.begin(
                step=BuildStep.READ_PULL_REQUESTS, total_count=len(references)
            )
            for _ in self.pull_request_source.read_together(references=references):
                self.progress.advance()
            self.progress.begin(
                step=BuildStep.WRITE_PLAN_PAGES,
                total_count=sum(len(site.plan_sources) for site in sites),
            )
            repositories = [
                self.build_repository(site=site, output=output)
                if isinstance(site, RepositorySite)
                else site
                for site in prepared
            ]
        summary = SiteSummary.over_repositories(repositories=repositories)
        if self.priority_policy is not None:
            self.progress.begin(step=BuildStep.RANK_WORK)
        ranking_panel = (
            None
            if self.priority_policy is None
            else RankingPanel(
                recommendations=self.write_recommendations(
                    output=output, policy=self.priority_policy
                ),
                file_url=self.recommendations_url,
            )
        )
        self.progress.begin(step=BuildStep.WRITE_HUB_PAGE)
        self.hub_page = HubPage(
            site=summary,
            stylesheet_url=self.stylesheet_url,
            api_root=self.address.api_root,
            ranking_panel=ranking_panel,
        )
        self.write_page(directory=output, html=self.hub_page.render())
        TextFile(path=output / SiteFile.STYLESHEET).write(
            text=SiteStylesheet().render()
        )
        (output / SiteFile.NO_JEKYLL).touch()
        SiteDigest(site_directory=output).write()
        self.progress.end()
        return summary

    def show_private_day(self, *, output: Path, private_day: PrivateDay) -> None:
        """
        Show the owner's own day on the hub page of a site only they are served.

        :param output: The directory :meth:`build` wrote the site into.
        :param private_day: The day.
        """
        self.hub_page = replace(
            self.hub_page, private_day_panel=PrivateDayPanel(private_day=private_day)
        )
        self.write_page(directory=output, html=self.hub_page.render())

    def prepare_repository(
        self, *, repository: Repository, scratch: Path, listed: ListedRepositoryPlans
    ) -> RepositorySite | RepositorySummary:
        """
        Fetch one repository's notes and check its plans out, listing them in *listed*.

        :param repository: The repository to publish.
        :param scratch: A directory of its own to fetch the notes into.
        :param listed: The plans of every repository prepared, which its plans'
            entries resolve against.
        :return: The repository's site, or its card when the site may not publish it or
            its notes cannot be read.
        """
        if (
            exclusion := self.publication_scope.exclusion_of(repository=repository)
        ) is not None:
            logger.warning(f"{repository} is not published: {exclusion}")
            self.progress.advance()
            return RepositorySummary.left_out(name=str(repository), reason=exclusion)
        notes = NotesBranch.fetch(
            repository=repository,
            branch=self.hub.notes_branch,
            remote_root=self.remote_root,
            scratch=scratch,
            progress=self.progress,
        )
        self.progress.advance()
        if notes is None:
            return RepositorySummary.left_out(
                name=str(repository), reason=f"cannot fetch {self.hub.notes_branch}"
            )
        try:
            site = RepositorySite(
                address=replace(
                    self.address, listed_repositories=self.hub.listed_repositories
                ),
                pull_request_source=self.pull_request_source,
                notes=notes,
                built_at=self.built_at,
                builder_login=self.builder_login,
                other_repositories=listed,
                progress=self.progress,
            )
        except PlansCheckoutFailedError as failure:
            logger.warning(failure.error_message())
            self.progress.name_unread(
                name=repository.full_name, reason=failure.error_output
            )
            return RepositorySummary.left_out(
                name=str(repository),
                reason=f"cannot check out its plans: {failure.error_output}",
            )
        listed.add(repository=repository, plans=site.plan_directory)
        return site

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
    ) -> PriorityPolicy | None:
        """
        :param registry: The repository whose notes hold the hub file.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
        :return: The policy the registry's notes hold, ``None`` when they hold none.
        """
        policy_text = NotesBranch.read_registry_file(
            registry=registry,
            path=RecommenderProjectLocation.PRIORITY_POLICY,
            remote_root=remote_root,
        )
        return (
            None if policy_text is None else PriorityPolicy.from_yaml(text=policy_text)
        )

    @property
    def plan_by_reference(self) -> dict[PlanReference, Plan]:
        """
        Each plan of the built repositories, by what names it.
        """
        return {
            reference: plan
            for site in self.built_repositories.values()
            for reference, plan in site.plan_by_reference.items()
        }

    @property
    def recommendations_url(self) -> str:
        """
        The address of the file holding the ranking of what to work on next.
        """
        return f"{self.address.hub_url}{SiteFile.RECOMMENDATIONS.as_posix()}"

    def write_recommendations(
        self, *, output: Path, policy: PriorityPolicy
    ) -> Recommendations:
        """
        Rank what the built repositories hold to work on and write the ranking as
        :attr:`SiteFile.RECOMMENDATIONS`.

        :param output: The site's root directory.
        :param policy: The policy to rank by.
        :return: The ranking as written.
        """
        owner = self.pull_request_source.account()
        ranked_work = WorkRanker(policy=policy).rank(
            repositories=SimultaneousCalls().answers(
                call=lambda site: site.work_for(owner=owner),
                items=self.built_repositories.values(),
            )
        )
        recommendations = Recommendations.from_ranked_work(
            ranked_work=ranked_work,
            locate_entry_point=lambda task: self.entry_point_of(task=task),
            awaiting_review_limit=policy.awaiting_review_limit,
            built_at=self.built_at,
        )
        TextFile(path=output / SiteFile.RECOMMENDATIONS).write(
            text=f"{json.dumps(recommendations.to_json(), indent=2)}\n"
        )
        return recommendations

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
            reads_changed_line_counts=priority_policy is not None,
            reads_review_threads=priority_policy is not None,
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
