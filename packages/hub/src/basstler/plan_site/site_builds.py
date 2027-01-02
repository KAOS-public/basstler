"""
Whether the plan site's repository still builds the site.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta

from krrood.patterns.specificity_ranking import SpecificityRule

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptReader, GitHubResponse
from basstler.github.exceptions import GitHubCallFailed
from basstler.github.repository import Repository
from basstler.github.run_listing import ListedRun, RunListing
from basstler.plan_site.dispatch_check import ReadRefusal
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import DailyBuildWorkflow, SiteWorkflow
from basstler.setup.report import CheckResult, CheckStatus

# %% the builds


@dataclass(frozen=True, kw_only=True)
class SiteBuilds:
    """
    The latest builds of one plan site.
    """

    site: SiteRepository
    """
    The repository that builds it.
    """

    runs: RunListing
    """
    Its latest builds, newest first.
    """

    failure: GitHubCallFailed | None = None
    """
    Why the builds could not be listed, ``None`` when they were.
    """

    has_no_workflow: bool = False
    """
    Whether the repository answers, but GitHub finds no site workflow in it.
    """

    scheduled_starts: RunListing = field(
        default_factory=lambda: RunListing(workflow_runs=[])
    )
    """
    The latest run of the daily workflow its schedule started, read only for an overdue
    site; empty too when it could not be read.
    """

    schedule_failure: GitHubCallFailed | None = None
    """
    Why :attr:`scheduled_starts` could not be read, ``None`` when it was, or when the
    site has no daily workflow.
    """

    checked_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    """
    The time the builds' age is measured at.
    """

    success_allowance: timedelta = timedelta(days=2)
    """
    The longest a site built daily goes without a successful build.
    """

    @classmethod
    def read(
        cls,
        *,
        client: GitHubAttemptReader,
        site: SiteRepository,
        checked_at: datetime | None = None,
    ) -> SiteBuilds:
        """
        :param client: What reads GitHub.
        :param site: The repository that builds the site.
        :param checked_at: The time to measure from, now when ``None``.
        :return: Its builds, or why they could not be listed.
        """
        repository = site.repository
        answer = client.attempt_get(
            path=RunListing.workflow_path(
                repository=repository, workflow=SiteWorkflow.location
            )
        )
        builds = cls(
            site=site,
            runs=cls.listing_from(answer=answer),
            failure=answer.failure,
            has_no_workflow=answer.is_not_found
            and client.attempt_get(path=repository.api_path).failure is None,
            checked_at=checked_at or datetime.now(UTC),
        )
        if not builds.is_overdue:
            return builds
        starts = client.attempt_get(
            path=RunListing.latest_scheduled_run_path(
                repository=repository, workflow=DailyBuildWorkflow.location
            )
        )
        return replace(
            builds,
            scheduled_starts=cls.listing_from(answer=starts),
            schedule_failure=None if starts.is_not_found else starts.failure,
        )

    @staticmethod
    def listing_from(*, answer: GitHubResponse) -> RunListing:
        """
        :param answer: GitHub's answer listing runs.
        :return: The runs, none when GitHub refused.
        """
        if answer.failure is not None:
            return RunListing(workflow_runs=[])
        return RunListing.from_json(data=answer.body)

    @property
    def latest_run(self) -> ListedRun | None:
        """
        :return: The latest build that ended, ``None`` when none tells anything.
        """
        return self.runs.deciding_run(workflow=SiteWorkflow.location)

    @property
    def latest_success(self) -> ListedRun | None:
        """
        :return: The latest build that succeeded, ``None`` when none listed did.
        """
        return self.runs.latest_success(workflow=SiteWorkflow.location)

    @property
    def is_overdue(self) -> bool:
        """
        :return: Whether the latest successful build is older than
            :attr:`success_allowance`.
        """
        return (
            self.latest_success is not None
            and self.checked_at - self.latest_success.created_at
            > self.success_allowance
        )

    @property
    def is_built_daily(self) -> bool:
        """
        :return: Whether GitHub is known to have started a build by schedule.
        """
        return bool(self.scheduled_starts.workflow_runs)

    @property
    def repository(self) -> Repository:
        """
        :return: The repository the builds run in.
        """
        return self.site.repository

    @property
    def state(self) -> SiteBuildState:
        """
        :return: Where the builds stand.
        """
        return SiteBuildState.most_applicable(builds=self)(builds=self)

    def result(self) -> CheckResult:
        """
        :return: The site's status and what was found.
        """
        return CheckResult(status=self.state.status, detail=self.state.describe())


# %% where the builds stand


@dataclass(frozen=True, kw_only=True)
class SiteBuildState(SpecificityRule, ABC):
    """
    Where the builds of the plan site stand; each subclass is one state, and exactly one
    :meth:`applies` to any builds.
    """

    builds: SiteBuilds
    """
    The builds in this state.
    """

    @classproperty
    @abstractmethod
    def status(cls) -> CheckStatus:
        """
        The status a site in this state gives its check.
        """

    @classmethod
    @abstractmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        """
        :param builds: The latest builds of a site.
        :return: Whether they are in this state.
        """

    @abstractmethod
    def describe(self) -> str:
        """
        :return: What was found, in a sentence that names the site repository.
        """


@dataclass(frozen=True, kw_only=True)
class SiteBuiltLately(SiteBuildState):
    """
    A build succeeded lately and none has failed since.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.OK

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return (
            builds.latest_run is not None
            and not builds.latest_run.failed
            and not builds.is_overdue
        )

    def describe(self) -> str:
        return f"{self.builds.repository.full_name} built the plan site lately"


@dataclass(frozen=True, kw_only=True)
class SiteBuildFailed(SiteBuildState):
    """
    The latest build that ended did not succeed.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.NEEDS_SETUP

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return builds.latest_run is not None and builds.latest_run.failed

    def describe(self) -> str:
        return (
            f"the plan site is not being updated: {self.builds.repository.full_name}'s "
            f"latest build is {self.builds.latest_run.outcome} "
            f"({self.builds.latest_run.web_url})"
        )


@dataclass(frozen=True, kw_only=True)
class SiteBuildsStopped(SiteBuildState):
    """
    No build has succeeded lately, though the site is built daily.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.NEEDS_SETUP

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return (
            builds.latest_run is not None
            and not builds.latest_run.failed
            and builds.is_overdue
            and builds.is_built_daily
        )

    def describe(self) -> str:
        repository = self.builds.repository
        latest_start = self.builds.scheduled_starts.workflow_runs[0]
        return (
            f"the plan site is not being updated: {repository.full_name} last built it "
            f"on {self.builds.latest_success.created_at:%Y-%m-%d}, though it is built "
            f"daily. The latest daily run, of {latest_start.created_at:%Y-%m-%d}, is "
            f"{latest_start.outcome} ({latest_start.web_url}). GitHub turns "
            f"{DailyBuildWorkflow.location.name} off once a public "
            "repository had no activity for 60 days: if it says so at "
            f"{repository.workflow_page_url(workflow=DailyBuildWorkflow.location)}, "
            "press Enable workflow there; otherwise look at the builds at "
            f"{repository.workflow_page_url(workflow=SiteWorkflow.location)}"
        )


@dataclass(frozen=True, kw_only=True)
class SiteNotKnownToBuildDaily(SiteBuildState):
    """
    No build has succeeded lately, but nothing shows the site is built without a push.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.INFORMATIONAL

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return (
            builds.latest_run is not None
            and not builds.latest_run.failed
            and builds.is_overdue
            and not builds.is_built_daily
            and builds.schedule_failure is None
        )

    def describe(self) -> str:
        return (
            f"{self.builds.repository.full_name} last built the plan site on "
            f"{self.builds.latest_success.created_at:%Y-%m-%d}; no daily build of it is "
            "known, so there may have been no push since"
        )


@dataclass(frozen=True, kw_only=True)
class SiteScheduleUnreadable(SiteBuildState):
    """
    No build has succeeded lately, and GitHub did not say whether one starts daily.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.INFORMATIONAL

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return (
            builds.latest_run is not None
            and not builds.latest_run.failed
            and builds.schedule_failure is not None
        )

    def describe(self) -> str:
        return (
            f"{self.builds.repository.full_name} last built the plan site on "
            f"{self.builds.latest_success.created_at:%Y-%m-%d}; whether it is built "
            "daily could not be read: "
            f"{ReadRefusal(failure=self.builds.schedule_failure).describe()}"
        )


@dataclass(frozen=True, kw_only=True)
class SiteWorkflowMissing(SiteBuildState):
    """
    The site repository holds no workflow that builds the site.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.NEEDS_SETUP

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return builds.has_no_workflow

    def describe(self) -> str:
        return (
            f"GitHub finds no {SiteWorkflow.location.name} in "
            f"{self.builds.repository.full_name}, so nothing builds the plan site - "
            "publish it again to write the workflow"
        )


@dataclass(frozen=True, kw_only=True)
class SiteNeverBuilt(SiteBuildState):
    """
    The site repository holds the workflow, which has never run.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.NEEDS_SETUP

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return builds.failure is None and not builds.runs.workflow_runs

    def describe(self) -> str:
        return (
            f"{self.builds.repository.full_name} has never built the plan site - see "
            f"{self.builds.repository.actions_url}"
        )


@dataclass(frozen=True, kw_only=True)
class SiteBuildResultPending(SiteBuildState):
    """
    The only build that tells anything has not ended.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.UNVERIFIED

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return bool(builds.runs.workflow_runs) and builds.latest_run is None

    def describe(self) -> str:
        return (
            f"{self.builds.repository.full_name}'s build has not ended - see "
            f"{self.builds.repository.actions_url}"
        )


@dataclass(frozen=True, kw_only=True)
class SiteBuildsUnreadable(SiteBuildState):
    """
    GitHub did not list the builds.
    """

    @classproperty
    def status(cls) -> CheckStatus:
        return CheckStatus.INFORMATIONAL

    @classmethod
    def applies(cls, *, builds: SiteBuilds) -> bool:
        return builds.failure is not None and not builds.has_no_workflow

    def describe(self) -> str:
        return (
            f"not checked - the builds of {self.builds.repository.full_name} could not "
            f"be read: {' '.join(self.builds.failure.error_message().split())}"
        )
