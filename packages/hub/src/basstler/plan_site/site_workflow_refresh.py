"""
Write the plan site's workflows as this release writes them when the site repository
holds older ones, such as one calling basstler's build where it no longer lives, or
lacks the one building daily.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.plan_site.site_workflow_refresh
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import (
    InstalledBuild,
    ReleaseVersion,
    SharedPublishedReleases,
)
from basstler.package_map import Distribution
from basstler.plan_site.build_start import recorded_site
from basstler.plan_site.exceptions import WriteAccessRefusal
from basstler.plan_site.publication import SiteWorkflowsWrite, clone_publication
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import DailyBuildWorkflow
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.standard_streams import StandardStreamHandler
from basstler.upstream_reviews.action.branch import BasstlerSource

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the refresh


@dataclass(frozen=True, kw_only=True)
class SiteWorkflowRefresh:
    """
    Brings the workflows :attr:`site` holds up to date with this release.
    """

    site: SiteRepository
    """
    The repository whose workflow builds the plan site.
    """

    def prepare(self) -> Callable[[], str] | None:
        """
        Read whether the site's workflows are out of date, changing nothing.

        :return: What writes the current ones and answers what was written; ``None``
            when the site repository holds those or no site workflow, or a newer release
            is published, whose workflows this one would revert. For a build that may
            lack the latest release, what answers why nothing is written.
        """
        releases = SharedPublishedReleases(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=Path.cwd()
            ),
            remote=BasstlerProject.repository.clone_url,
        )
        installed = ReleaseVersion.installed()
        if installed is None:
            build = InstalledBuild.read()
            missing = releases.latest_not_in(build=build)
            if missing is not None:
                return lambda: self.describe_left_alone(build=build, release=missing)
        elif releases.is_ahead_of(installed=installed):
            return None
        write = clone_publication(
            BasstlerSource.LATEST_RELEASE.value, self.site.repository.full_name
        ).prepare_site_workflow_refresh()
        return None if write is None else lambda: self.carry_out(write=write)

    def carry_out(self, *, write: SiteWorkflowsWrite) -> str:
        """
        :param write: What writes the site's outdated workflows.
        :return: What was written, once it is: a site missing only its daily build was
            not failing, and is not said to have been. Who can add that build, where
            this credential may not write to the site repository.
        :raises PublicationPushRefusedError: If the push is refused for another reason.
        """
        if write.replaces_the_build:
            return self.write_and_describe(write=write)
        push = write.attempt()
        if WriteAccessRefusal.is_reported_in(error_output=push.error_output):
            return self.describe_missing_daily_build()
        return self.add_daily_build_and_describe(
            write=lambda: write.publication.raise_if_refused(push=push)
        )

    def describe_left_alone(
        self, *, build: InstalledBuild, release: ReleaseVersion
    ) -> str:
        """
        :param build: The build the session runs.
        :param release: The published release it may lack.
        :return: Why the site workflow was left as it is, and what helps where the
            build is of a current checkout.
        """
        left_alone = (
            f"the site workflow on {self.site.repository.full_name} was left as it is: "
            f"this build of basstler, {build.version},"
        )
        if build.upcoming_release is None:
            return (
                f"{left_alone} cannot be told to be newer than the published "
                f"{release.tag}"
            )
        install = ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND.run()
        install.check_returncode()
        return (
            f"{left_alone} counts as older than the published {release.tag}. If its "
            "checkout is current, fetch the whole history with its tags there (`git "
            "fetch --tags`, with `--unshallow` in a shallow clone) and reinstall it: "
            f"{install.stdout.strip()} --reinstall-package {Distribution.META_PACKAGE}"
        )

    def write_and_describe(self, *, write: Callable[[], None]) -> str:
        """
        :param write: What writes the current site workflow.
        :return: What was written, once it is.
        """
        write()
        return (
            f"the site workflow on {self.site.repository.full_name} was out of date, so "
            "its builds could fail; it now calls basstler's current build"
        )

    def add_daily_build_and_describe(self, *, write: Callable[[], None]) -> str:
        """
        :param write: What writes the workflow starting the daily build.
        :return: What was written, once it is.
        """
        write()
        return (
            f"{self.site.repository.full_name} now also builds the plan site daily, "
            f"started by {DailyBuildWorkflow.location.name}"
        )

    def describe_missing_daily_build(self) -> str:
        """
        :return: That the daily build is not installed, and who can add it.
        """
        repository = self.site.repository.full_name
        return (
            f"this release's daily build of the plan site is not installed in "
            f"{repository} yet, and this session may not write there; the next session "
            "of someone who may write to it adds it"
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which takes no arguments.
"""


@app.default
def refresh_site_workflow() -> StackExitCode:
    """
    Print what :meth:`SiteWorkflowRefresh.prepare` answers once it is carried out, and
    nothing when no plan site lists this repository or it finds nothing to do.

    :return: :attr:`StackExitCode.SUCCESS`.
    """
    site = recorded_site()
    if site is None:
        return StackExitCode.SUCCESS
    write = SiteWorkflowRefresh(site=site).prepare()
    if write is not None:
        logger.info(write())
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
