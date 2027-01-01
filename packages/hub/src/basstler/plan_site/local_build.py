"""
Build the locally served plan site once, private repositories in full, ranking what to
work on next when the registry's notes hold a priority policy.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan_site.local_build --output <directory> \\
        --site-url <url> [--registry <owner/name>] [--repository <owner/name> ...] \\
        [--private-folder <directory>]
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from cyclopts import App, Parameter

from basstler.git.command_output import CommandOutputFile
from basstler.git.commands import TransientGitSetting
from basstler.github.client import (
    GitHubFullClient,
    GitHubRestClient,
    GitHubWriter,
)
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    PullRequestSource,
)
from basstler.github.remembering_client import RememberingGitHubClient
from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.plan_site.__main__ import HubSite
from basstler.plan_site.build_progress import (
    BuildProgressReader,
    BuildStep,
    ProgressLines,
    ProgressTeller,
)
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.local_site import NoConnectionFailure, SiteBuild
from basstler.plan_site.private_day.owner_policy import OwnerPolicy
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.publication_scope import EveryRepository
from basstler.recommender.priority_policy import PriorityPolicy

# %% building


class LocalBuildOption(StrEnum):
    """
    The options of :func:`build`, as the command line spells them.
    """

    OUTPUT = "--output"
    SITE_URL = "--site-url"


def build_local_site(
    selection: RepositorySelection,
    address: SiteAddress,
    pull_request_source: PullRequestSource,
    output: Path,
    github: GitHubWriter | None = None,
    priority_policy: PriorityPolicy | None = None,
    built_at: datetime | None = None,
    progress: ProgressTeller | None = None,
) -> HubSite:
    """
    :param selection: Which repositories to publish.
    :param address: The address the site is served from.
    :param pull_request_source: Where the live pull request state comes from.
    :param output: The directory to write the site into.
    :param github: What lists the viewer's repositories.
    :param priority_policy: The policy to rank what to work on next by, ``None`` to
        rank nothing.
    :param built_at: The moment of the build, ``None`` for now.
    :param progress: What tells how far the build is, ``None`` to tell nobody.
    :return: The site, built.
    """
    progress = progress or ProgressTeller()
    progress.begin(step=BuildStep.LIST_REPOSITORIES)
    hub = selection.hub(github=github or GitHubRestClient(), site_url=address.site_url)
    progress.advance(count=len(hub.repositories))
    site = HubSite(
        address=address,
        pull_request_source=pull_request_source,
        hub=hub,
        publication_scope=EveryRepository(),
        remote_root=selection.remote_root,
        priority_policy=priority_policy,
        built_at=built_at or datetime.now(tz=UTC),
        progress=progress,
    )
    site.build(output=output)
    return site


def pull_requests_as_viewer(
    *, is_ranked: bool, client: GitHubFullClient | None = None
) -> PullRequestSource:
    """
    :param is_ranked: Whether the site ranks what to work on next, which takes more
        reads.
    :param client: What reads GitHub, ``None`` for a client of its own.
    :return: Where the state of the pull requests comes from, as the viewer ``gh`` is
        logged in as.
    """
    return GitHubPullRequestSource.from_environment(
        client=client or RememberingGitHubClient.for_many_reads(),
        reads_mergeable_states=True,
        reads_changed_line_counts=is_ranked,
        reads_review_threads=is_ranked,
    )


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

    progress_readers: tuple[BuildProgressReader, ...] = ()
    """
    Who follows how far the build is.
    """

    def build(self, *, output: Path) -> str | None:
        lent = TransientGitSetting(
            key=f"credential.{GitHubAddress.WEB}.helper",
            value=GitHubLoginLendingRunner.credential_helper,
        ).variables(environment=os.environ)
        completed = self._followed_run(
            command=(*self.command, LocalBuildOption.OUTPUT, output.as_posix()),
            environment={**os.environ, **lent},
        )
        failure = None
        if completed.returncode != 0:
            failure = self.failure_of(completed=completed)
            progress = ProgressLines().last_progress_in(output=completed.stdout)
            if progress is not None and progress.lacks_connection:
                failure = NoConnectionFailure(failure)
        for reader in self.progress_readers:
            reader.finish(failure=failure)
        return failure

    def _followed_run(
        self, *, command: tuple[str, ...], environment: dict[str, str]
    ) -> subprocess.CompletedProcess[str]:
        """
        Run a build, telling :attr:`progress_readers` each state it prints.

        :param command: The command that builds.
        :param environment: The environment it runs in.
        :return: The build.
        """
        printed = []
        # In a file: nobody reads a second pipe while the first is followed.
        with CommandOutputFile.opened() as error_output:
            with subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=error_output.file,
                encoding="utf-8",
                env=environment,
            ) as process:
                for line in process.stdout:
                    printed.append(line)
                    progress = ProgressLines().progress_in(line=line)
                    if progress is None:
                        continue
                    for reader in self.progress_readers:
                        reader.show(progress=progress)
            return subprocess.CompletedProcess(
                args=command,
                returncode=process.returncode,
                stdout="".join(printed),
                stderr=error_output.text(),
            )

    def failure_of(self, *, completed: subprocess.CompletedProcess[str]) -> str:
        """
        :param completed: A build that failed.
        :return: What the server says of it.
        """
        return "\n".join(completed.stderr.splitlines()[-self.reported_lines :])


# %% the command


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class LocalBuildSettings:
    """
    What the server asks a build of its site for.
    """

    site_url: str
    """
    The address the site is served from, by the server its pages read GitHub through.
    """

    registry: RepositoryOption = None
    """
    The repository whose notes hold the hub file.
    """

    repository: RepositoryArguments = ()
    """
    The only repositories to publish, every one when none is named.
    """

    remote_root: str = GitHubAddress.WEB.value
    """
    Where repositories are fetched from: GitHub, or a directory standing in for it.
    """

    @property
    def selection(self) -> RepositorySelection:
        """
        Which repositories to publish.
        """
        return RepositorySelection(
            registry=self.registry,
            narrowed_to=self.repository,
            remote_root=self.remote_root,
        )

    @property
    def address(self) -> SiteAddress:
        """
        The site's address, whose pages read GitHub through the server.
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
    settings: LocalBuildSettings, *, output: Path, private_folder: Path | None = None
) -> None:
    """
    Build the site as the viewer ``gh`` is logged in as.

    :param output: The directory to write the site into.
    :param private_folder: The folder with the owner's private inputs, whose day last
        made is shown on the hub page.
    """
    with ProgressTeller(readers=(ProgressLines(),)) as progress:
        progress.begin(step=BuildStep.READ_POLICY)
        selection = settings.selection
        priority_policy = (
            selection.priority_policy()
            if private_folder is None
            else OwnerPolicy(private_folder=private_folder, selection=selection).policy
        )
        is_ranked = priority_policy is not None
        site = build_local_site(
            selection,
            settings.address,
            pull_requests_as_viewer(is_ranked=is_ranked),
            output,
            priority_policy=priority_policy,
            progress=progress,
        )
        if private_folder is None or not is_ranked:
            return
        private_day = PrivateDayFolder(private_folder=private_folder).read_day()
        if private_day is not None:
            site.show_private_day(output=output, private_day=private_day)


if __name__ == "__main__":
    app()
