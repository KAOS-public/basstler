"""
Build the locally served plan site once, private repositories in full, ranking what to
work on next when the hub registry's notes hold a priority policy.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan_site.local_build --output <directory> \\
        --site-url <url> [--registry <owner/name>] [--repository <owner/name> ...]
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commands import TransientGitSetting
from basstler.github.client import GitHubRestClient, GitHubWriter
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
from basstler.recommender.priority_policy import PriorityPolicy

# %% building


class LocalBuildOption(StrEnum):
    """
    The options of :func:`build`, as the command line spells them.
    """

    OUTPUT = "--output"
    SITE_URL = "--site-url"
    REGISTRY = "--registry"


HubRegistryOption = Annotated[
    RepositoryOption, Parameter(name=LocalBuildOption.REGISTRY)
]
"""
The hub registry given on the command line: the repository whose notes hold the hub
file.
"""


def build_local_site(
    selection: RepositorySelection,
    address: SiteAddress,
    pull_request_source: PullRequestSource,
    output: Path,
    github: GitHubWriter | None = None,
    priority_policy: PriorityPolicy | None = None,
) -> None:
    """
    :param selection: Which repositories to publish.
    :param address: The address the site is served from.
    :param pull_request_source: Where the live pull request state comes from.
    :param output: The directory to write the site into.
    :param github: What lists the viewer's repositories.
    :param priority_policy: The policy to rank what to work on next by, ``None`` to
        rank nothing.
    """
    hub = selection.hub(github=github or GitHubRestClient(), site_url=address.site_url)
    HubSite(
        address=address,
        pull_request_source=pull_request_source,
        hub=hub,
        publication_scope=EveryRepository(),
        remote_root=selection.remote_root,
        priority_policy=priority_policy,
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
            key=f"credential.{GitHubAddress.WEB}.helper",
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

app = App(help=__doc__)
"""
The command.
"""


@app.default
def build(
    *,
    output: Path,
    site_url: str,
    hub_registry: HubRegistryOption = None,
    repository: RepositoryArguments = (),
) -> None:
    """
    Build the site as the viewer ``gh`` is logged in as.

    :param output: The directory to write the site into.
    :param site_url: The address the site is served from, by the server its pages read
        GitHub through.
    :param hub_registry: The repository whose notes hold the hub file.
    :param repository: The only repositories to publish, every one when none is named.
    """
    selection = RepositorySelection(hub_registry=hub_registry, narrowed_to=repository)
    priority_policy = selection.priority_policy()
    ranks = priority_policy is not None
    build_local_site(
        selection,
        SiteAddress(
            site_url=site_url,
            api_root=LocalSiteServer.api_root_under(site_url=site_url),
        ),
        GitHubPullRequestSource.from_environment(
            reads_mergeable_states=True,
            reads_changed_line_counts=ranks,
            reads_review_threads=ranks,
        ),
        output,
        priority_policy=priority_policy,
    )


if __name__ == "__main__":
    app()
