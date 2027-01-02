"""
Build the locally served plan site once, private repositories in full, ranking what to
work on next.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.plan_site.local_build --output <directory> \\
        --site-url <url> [--registry <owner/name>] \\
        [--repository <owner/name> ...]
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from cyclopts import App, Parameter

from basstler.git.commands import TransientGitSetting
from basstler.git_configuration import NamedConfigurationKey
from basstler.github.client import GitHubRestClient
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    PullRequestSource,
)
from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.plan_site.__main__ import HubSite
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import SiteBuild
from basstler.plan_site.publication_scope import EveryRepository

# %% building


class LocalBuildOption(StrEnum):
    """
    The options of :func:`build`, as the command line spells them.
    """

    OUTPUT = "--output"
    SITE_URL = "--site-url"


@dataclass(frozen=True, kw_only=True)
class LocalSiteBuild:
    """
    Builds the locally served site in this process.
    """

    selection: RepositorySelection
    """
    Which repositories to publish, and whose policy ranks what to work on next.
    """

    address: SiteAddress
    """
    The address the site is served from.
    """

    pull_request_source: PullRequestSource
    """
    Where the live pull request state comes from.
    """

    def build(self, *, output: Path) -> None:
        """
        :param output: The directory to write the site into.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        """
        HubSite(
            address=self.address,
            pull_request_source=self.pull_request_source,
            hub=self.selection.hub(
                github=GitHubRestClient(), site_url=self.address.site_url
            ),
            publication_scope=EveryRepository(),
            remote_root=self.selection.remote_root,
            priority_policy=self.selection.priority_policy(),
            policy_repository=self.selection.registry,
        ).build(output=output)


@dataclass(frozen=True, kw_only=True)
class SubprocessSiteBuild(SiteBuild):
    """
    Builds the site in a process of its own, with ``gh``'s login lent to its git, so a
    build that fails leaves the server running and says why.
    """

    command: tuple[str, ...]
    """
    The command that builds, given the directory to write into as its last words.
    """

    reported_lines: int = 20
    """
    How many lines from the end of a failed build's error output are reported.
    """

    def build(self, *, output: Path) -> str | None:
        lent = TransientGitSetting(
            key=NamedConfigurationKey.CREDENTIAL_HELPER.key(name=GitHubAddress.WEB),
            value=GitHubLoginLendingRunner.credential_helper,
        ).variables(environment=os.environ)
        completed = subprocess.run(
            [*self.command, LocalBuildOption.OUTPUT, str(output)],
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, **lent},
        )
        if completed.returncode == 0:
            return None
        return "\n".join(completed.stderr.splitlines()[-self.reported_lines :])


# %% the command


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class ServedDirectory:
    """
    Where a build goes, and the address it is served at from there.
    """

    output: Path
    """
    The directory to write the site into.
    """

    site_url: str
    """
    The address the site is served from, by the server its pages read GitHub through.
    """

    @property
    def address(self) -> SiteAddress:
        """
        The site's address, with the root its pages read GitHub under.
        """
        return SiteAddress(
            site_url=self.site_url,
            api_root=LocalSiteServer.api_root_under(site_url=self.site_url),
        )


app = App(help=__doc__)
"""
The command.
"""


@app.default
def build(
    *,
    directory: ServedDirectory,
    registry: RepositoryOption = None,
    repository: RepositoryArguments = (),
) -> None:
    """
    Build the site as the viewer ``gh`` is logged in as.

    :param directory: Where the build goes.
    :param registry: The repository whose notes hold the hub file.
    :param repository: The only repositories to publish, every one when none is named.
    """
    LocalSiteBuild(
        selection=RepositorySelection(registry=registry, narrowed_to=repository),
        address=directory.address,
        pull_request_source=GitHubPullRequestSource.from_environment(
            reads_mergeable_states=True,
            reads_changed_line_counts=True,
            reads_review_threads=True,
        ),
    ).build(output=directory.output)


if __name__ == "__main__":
    app()
