"""
Whether the plan site's repository still builds the site.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from basstler.github.client import GitHubAttemptReader
from basstler.github.exceptions import GitHubCallFailed
from basstler.github.run_listing import ListedRun, RunListing
from basstler.github.states import CheckOutcome
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import SiteWorkflow
from basstler.setup.report import CheckResult, CheckStatus

# %% where the builds stand


class SiteBuildState(StrEnum):
    """
    Where the builds of the plan site stand.
    """

    BUILT = "built"
    """
    A build succeeded lately and none has failed since.
    """

    FAILED = "failed"
    """
    The latest build that ended did not succeed.
    """

    STOPPED = "stopped"
    """
    No build has succeeded lately, though the site is built daily.
    """

    NEVER_BUILT = "never built"
    """
    The site repository has no build.
    """

    NO_RESULT_YET = "no result yet"
    """
    The only build that tells anything has not ended.
    """

    UNREADABLE = "unreadable"
    """
    GitHub did not list the builds.
    """

    @property
    def status(self) -> CheckStatus:
        """
        :return: The status a site in this state gives its check.
        """
        match self:
            case SiteBuildState.BUILT:
                return CheckStatus.OK
            case SiteBuildState.NO_RESULT_YET:
                return CheckStatus.UNVERIFIED
            case SiteBuildState.UNREADABLE:
                return CheckStatus.INFORMATIONAL
            case _:
                return CheckStatus.NEEDS_SETUP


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
        answer = client.attempt_get(path=RunListing.path(repository=site.repository))
        builds = cls(
            site=site,
            runs=RunListing(workflow_runs=[])
            if answer.failure is not None
            else RunListing.from_json(data=answer.body).select(
                workflow=SiteWorkflow.location
            ),
            failure=answer.failure,
        )
        return builds if checked_at is None else replace(builds, checked_at=checked_at)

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
    def state(self) -> SiteBuildState:
        """
        :return: Where the builds stand.
        """
        if self.failure is not None:
            return SiteBuildState.UNREADABLE
        if not self.runs.workflow_runs:
            return SiteBuildState.NEVER_BUILT
        if self.latest_run is None:
            return SiteBuildState.NO_RESULT_YET
        if self.latest_run.outcome is not CheckOutcome.SUCCESS:
            return SiteBuildState.FAILED
        if self.checked_at - self.latest_success.created_at > self.success_allowance:
            return SiteBuildState.STOPPED
        return SiteBuildState.BUILT

    def describe(self) -> str:
        """
        :return: What was found, in a sentence that names the site repository.
        """
        name = self.site.repository.full_name
        actions = f"{self.site.repository.url}/actions"
        match self.state:
            case SiteBuildState.BUILT:
                return f"{name} built the plan site lately"
            case SiteBuildState.FAILED:
                return (
                    f"the plan site is not being updated: {name}'s latest build is "
                    f"{self.latest_run.outcome} ({self.latest_run.web_url})"
                )
            case SiteBuildState.STOPPED:
                return (
                    f"the plan site is not being updated: {name} last built it on "
                    f"{self.latest_success.created_at:%Y-%m-%d} - see {actions}"
                )
            case SiteBuildState.NEVER_BUILT:
                return f"{name} has never built the plan site - see {actions}"
            case SiteBuildState.NO_RESULT_YET:
                return f"{name}'s build has not ended - see {actions}"
            case SiteBuildState.UNREADABLE:
                return (
                    f"not checked - the builds of {name} could not be read: "
                    f"{' '.join(self.failure.error_message().split())}"
                )

    def result(self) -> CheckResult:
        """
        :return: The site's status and what was found.
        """
        return CheckResult(status=self.state.status, detail=self.describe())
