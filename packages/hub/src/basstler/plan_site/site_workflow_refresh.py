"""
Write the plan site workflow as this release writes it when the site repository holds an
older one, such as one calling basstler's build where it no longer lives.

Usage:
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
from basstler.github.release_version import ReleaseVersion, SharedPublishedReleases
from basstler.plan_site.build_start import recorded_site
from basstler.plan_site.publication import clone_publication
from basstler.plan_site.site_repository import SiteRepository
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
    Brings the site workflow :attr:`site` holds up to date with this release.
    """

    site: SiteRepository
    """
    The repository whose workflow builds the plan site.
    """

    def prepare(self) -> Callable[[], str] | None:
        """
        Read whether the site workflow is out of date, changing nothing.

        :return: What writes the current one and answers what was written; ``None`` when
            the site repository holds the current one or none, or a newer release than
            this one is published, whose workflow this one would revert.
        """
        releases = SharedPublishedReleases(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=Path.cwd()
            ),
            remote=BasstlerProject.repository.clone_url,
        )
        if releases.is_ahead_of(installed=ReleaseVersion.installed()):
            return None
        write = clone_publication(
            BasstlerSource.LATEST_RELEASE.value, self.site.hosting_repository.full_name
        ).prepare_site_workflow_refresh()
        return None if write is None else lambda: self.write_and_describe(write=write)

    def write_and_describe(self, *, write: Callable[[], None]) -> str:
        """
        :param write: What writes the current site workflow.
        :return: What was written, once it is.
        """
        write()
        return (
            f"the site workflow on {self.site.hosting_repository.full_name} was out of date, so "
            "its builds could fail; it now calls basstler's current build"
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which takes no arguments.
"""


@app.default
def refresh_site_workflow() -> StackExitCode:
    """
    Print what was written once the site workflow is brought up to date, and nothing
    when no plan site lists this repository or :meth:`SiteWorkflowRefresh.prepare` finds
    nothing to write.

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
