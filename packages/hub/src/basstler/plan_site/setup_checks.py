"""
The setup checks of the plan site: whether a push starts its build, and whether this
session can.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptClient, GitHubRestClient
from basstler.github.repository_visibility import (
    RepositoryVisibility,
    VisibilityReading,
)
from basstler.locations import ClaudeCodeVariable
from basstler.plan_site import publication
from basstler.plan_site.build_start import NO_SITE_REPOSITORY, SharedSiteAccess
from basstler.plan_site.dispatch_check import DispatchCheck
from basstler.plan_site.site_builds import SiteBuilds
from basstler.plan_site.site_record import FetchedSiteRecord
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.setup.checks import SetupCheck
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.setup.steps import resolve_repository

# %% starting the build on a push


@dataclass(frozen=True, kw_only=True)
class PlanSiteCheck(SetupCheck):
    """
    A push to the notes branch starts the plan site's build, which no clone has to have.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Reads each published repository's token and dispatch runs, and whether the clone's
    own is private.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLAN_SITE

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        record = FetchedSiteRecord(notes=notes)
        if record.has_dispatch_workflow:
            check = DispatchCheck.read_recorded(record=record, client=self.client)
            return replace(
                check.result(), other_repositories=tuple(check.other_results())
            )
        return CheckResult(
            status=CheckStatus.INFORMATIONAL,
            detail="not checked - the branch that would start the build doesn't exist "
            "yet"
            if notes.serving_remote is None
            else self.publication_advice(record=record),
        )

    def publication_advice(self, *, record: FetchedSiteRecord) -> str:
        """
        :param record: Notes without the workflow starting the build.
        :return: What the workflow's absence means, and the command adding it; for a
            repository GitHub says is private, how to serve its plans locally.
        """
        location = record.notes.branch.location
        repository = resolve_repository(
            record.notes.branch.git.working_directory, location.remote
        )
        if (
            repository is not None
            and self.client.has_credential
            and VisibilityReading.read(
                github=self.client, repository=repository
            ).visibility
            is RepositoryVisibility.PRIVATE
        ):
            return LocalSiteRecommendation.advise_on_private(repository)
        branch_name = location.branch
        command = f"{Path(sys.executable).as_posix()} -m {publication.__name__}"
        hub = record.hub()
        if hub is None or hub.site_url is None:
            return (
                f"'{branch_name}' does not start a plan site build - to publish this "
                f"repository's plans, run: {command}"
            )
        return (
            f"the plan site {hub.site_url} exists, but '{branch_name}' has no workflow "
            f"starting its build on a push - to add it, run: {command}"
        )


# %% the builds themselves


@dataclass(frozen=True, kw_only=True)
class PlanSiteBuildsCheck(SetupCheck):
    """
    The plan site's repository builds the site, so its pages are up to date.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Reads the site repository's builds.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLAN_SITE_BUILDS

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        record = FetchedSiteRecord(notes=notes)
        site = (
            record.site_repository()
            if notes.serving_remote is not None and record.lists_a_site
            else None
        )
        if site is None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="not checked - no plan site is known to list this repository",
            )
        return SiteBuilds.read(client=self.client, site=site).result()


# %% starting the build in this session


@dataclass(frozen=True, kw_only=True)
class PlanSiteAccessCheck(SetupCheck):
    """
    A cloud session reaches the repository the plan site is built in, so a plan save can
    start the build; elsewhere a missing access is only context.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Reads the site repository.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLAN_SITE_ACCESS

    def result(self, *, clone: InspectedClone) -> CheckResult:
        notes = clone.fetched_notes()
        if notes.serving_remote is None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="not checked - the branch that would list the plan site doesn't "
                "exist yet",
            )
        record = FetchedSiteRecord(notes=notes)
        if not record.lists_a_site:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail="no plan site lists this repository, so no build is started",
            )
        site = record.site_repository()
        if site is None:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL, detail=NO_SITE_REPOSITORY
            )
        in_cloud_session = ClaudeCodeVariable.REMOTE.is_true()
        missing = SharedSiteAccess(site=site).missing_access(
            client=self.client, in_cloud_session=in_cloud_session
        )
        if missing is None:
            return CheckResult(
                status=CheckStatus.OK,
                detail="this session can start the plan site's build",
            )
        return CheckResult(
            status=CheckStatus.NEEDS_SETUP
            if in_cloud_session
            else CheckStatus.INFORMATIONAL,
            detail=" ".join(missing.split()),
        )
