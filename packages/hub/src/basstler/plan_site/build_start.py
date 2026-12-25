"""
Start the plan site's build with this session's own GitHub credential, after a push to
the notes branch, and print whether it started; or check, before any push, that it can.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan_site.build_start
    "${BASSTLER_PYTHON}" -m basstler.plan_site.build_start check-access
"""

from __future__ import annotations

import os
from datetime import timedelta
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from cyclopts import App

from basstler.markdown_code_block import CodeBlockLanguage
from basstler.git.remote import Remote
from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.client import (
    GitHubAttemptClient,
    GitHubResponse,
    GitHubRestClient,
)
from basstler.github.credential import GitHubCommand
from basstler.github.repository_attachment import RepositoryAttachment
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.workflow_run import WorkflowDispatch
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.locations import ClaudeCodeVariable, WorkflowLocation
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.maintenance.landed_closing import ClosedAsLanded
from basstler.maintenance.landed_closing_follow_up import LandedClosingFollowUp
from basstler.git.personal_notes import PersonalNotesLocation
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.shared_read import SharedRead
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% exit statuses


class BuildStartExitCode(ExitCode):
    """
    What this command's exit status tells its caller, apart from its errors'.
    """

    SUCCESS = 0
    """
    The command printed its answer, or had nothing to say.
    """

    PLAN_SITE_UNRESOLVED = 14
    """
    No repository the plan site is built in was found; the output says where. No error
    of the command ends with this status.
    """


# %% the outcome

NO_SITE_REPOSITORY = (
    "no repository the plan site is built in was found on the configured notes remote, "
    "so a plan save starts no build"
)
"""
What is said where the notes record no site repository.
"""

BUILD_START_COMMAND = f'"${{{SiteBasstlerVariable.PYTHON}}}" -m {__spec__.name}'
"""
The command line that starts the build again, once this session can.
"""


@dataclass(frozen=True, kw_only=True)
class SiteAccess:
    """
    Whether this session's credential reaches :attr:`site`, and how to make it reach it.
    """

    site: SiteRepository
    """
    The repository whose build a plan save starts.
    """

    retry_command: str = BUILD_START_COMMAND
    """
    The command that does what failed, once this session reaches :attr:`site`.
    """

    attachment_benefit: str = (
        "every plan save then updates the plan site within a minute, without a stored "
        "token"
    )
    """
    What attaching :attr:`site` gives the user, said when asking them to allow it.
    """

    def read(self, *, client: GitHubAttemptClient) -> GitHubResponse:
        """
        :param client: Reads the site repository.
        :return: GitHub's answer, which never raises for a refusal.
        """
        return client.attempt_get(path=self.site.repository.api_path)

    def missing_access(
        self, *, client: GitHubAttemptClient, in_cloud_session: bool
    ) -> str | None:
        """
        :param client: Reads the site repository.
        :param in_cloud_session: Whether this runs in a Claude Code cloud session.
        :return: Why a plan save could not start the build now and how this session
            gets the access, ``None`` when it has it.
        """
        read = self.read(client=client)
        if read.failure is None:
            return None
        return (
            f"A plan save cannot start the build in {self.site.repository.full_name} "
            f"yet ({read.failure.error_message()}). {self.remedy(in_cloud_session=in_cloud_session)}"
        )

    def remedy(self, *, in_cloud_session: bool) -> str:
        """
        :param in_cloud_session: Whether this runs in a Claude Code cloud session.
        :return: How this session gets the access, and :attr:`retry_command` to run
            then.
        """
        repository = self.site.repository
        if not in_cloud_session:
            return "\n".join(
                [
                    f"Log gh in with an account that can run workflows in "
                    f"{repository.full_name}, then run {self.retry_command}:",
                    "",
                    CodeBlockLanguage.BASH.fenced(content=GitHubCommand.LOG_IN),
                ]
            )
        return RepositoryAttachment(
            repository=repository,
            retry_command=self.retry_command,
            benefit=self.attachment_benefit,
        ).instruction()


@dataclass(frozen=True, kw_only=True)
class SiteRepositoryRead(SharedRead[GitHubResponse]):
    """
    The read of :attr:`access`'s site repository, made once in a process.
    """

    access: SiteAccess
    """
    The access read.
    """

    client: GitHubAttemptClient = field(compare=False)
    """
    What makes the read, where nobody made it yet.
    """

    def read(self) -> GitHubResponse:
        return self.access.read(client=self.client)


@dataclass(frozen=True, kw_only=True)
class SharedSiteAccess(SiteAccess):
    """
    The access this session had when something in this process first asked.
    """

    def read(self, *, client: GitHubAttemptClient) -> GitHubResponse:
        """
        :meth:`SiteAccess.read`, made once in this process.
        """
        return SiteRepositoryRead(
            access=SiteAccess(site=self.site), client=client
        ).answer()


@dataclass(frozen=True, kw_only=True)
class BuildStart:
    """
    The attempt to start :attr:`site`'s build workflow.
    """

    site: SiteRepository
    """
    The repository whose build is started.
    """

    response: GitHubResponse
    """
    GitHub's answer: to reading the site repository if that was refused, else to the
    dispatch.
    """

    @classmethod
    def attempt(
        cls, *, site: SiteRepository, client: GitHubAttemptClient
    ) -> BuildStart:
        """
        :param site: The site repository.
        :param client: Reads the site repository's default branch and sends the dispatch.
        :return: The attempt, which never raises for a refusal or a call with no answer.
        """
        read = SiteAccess(site=site).read(client=client)
        if read.failure is not None:
            return cls(site=site, response=read)
        dispatch = client.attempt_send(
            write=WorkflowDispatch(
                repository=site.repository,
                workflow_path=WorkflowLocation.PLAN_SITE,
                ref=RepositoryDetailsRead(repository=site.repository)
                .parse(body=read.body)
                .default_branch.name,
            )
        )
        return cls(site=site, response=dispatch)

    @property
    def started(self) -> bool:
        """:return: Whether GitHub accepted the dispatch."""
        return self.response.failure is None

    def describe(self, *, in_cloud_session: bool) -> str:
        """
        :param in_cloud_session: Whether this runs in a Claude Code cloud session.
        :return: What happened, and when the build did not start, how this session
            gets it to start.
        """
        repository = self.site.repository
        if self.started:
            return f"Started the plan site build in {repository.full_name}."
        return (
            f"Could not start the plan site build in {repository.full_name}: "
            f"{self.response.failure.error_message()}. The notes branch's dispatch "
            f"workflow still starts it if {PlanSiteSecret.TOKEN} is stored. "
            f"{SiteAccess(site=self.site).remedy(in_cloud_session=in_cloud_session)}"
        )


# %% after a maintenance pass


@dataclass(frozen=True, kw_only=True)
class PlanSiteRebuild(LandedClosingFollowUp):
    """
    Starts the plan site's build once a maintenance pass has closed pull requests, so the
    site shows their items done.
    """

    def respond_to_closing(self, *, closed: Sequence[ClosedAsLanded]) -> str | None:
        read = SiteRepository.attempt_recorded_on(
            notes_branch=recorded_notes_branch(silence_limit=None)
        )
        if read.failure is not None:
            return (
                "Could not start the plan site build: the personal notes, which record "
                f"the site, could not be read. Run {BUILD_START_COMMAND} once they can."
            )
        return None if read.site is None else start_build_in(site=read.site)


# %% the command line

app = App(help=__doc__)
"""
The command, which takes no arguments.
"""


def recorded_notes_branch(
    silence_limit: timedelta | None = NETWORK_TIMEOUT,
) -> RemoteBranch:
    """
    :param silence_limit: How long the branch's remote may stay silent, ``None`` for
        no limit.
    :return: This clone's notes branch, which records the plan site.
    """
    project_root = Path(
        os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
    )
    location = PersonalNotesLocation.resolve(
        project_root=project_root, environment=os.environ
    )
    return RemoteBranch(
        repository=Remote(
            git=replace(
                GitCommandRunner.build_with_network_timeout(
                    working_directory=project_root
                ),
                silence_limit=silence_limit,
            ),
            location=location.remote,
        ),
        name=location.branch,
    )


def recorded_site(
    silence_limit: timedelta | None = NETWORK_TIMEOUT,
) -> SiteRepository | None:
    """
    :param silence_limit: How long the notes branch's remote may stay silent,
        ``None`` for no limit.
    :return: The site repository this clone's notes branch records, ``None`` when no
        plan site lists this repository.
    :raises GitCommandFailed: If the notes branch cannot be read.
    """
    return SiteRepository.recorded_on(
        notes_branch=recorded_notes_branch(silence_limit=silence_limit)
    )


def start_recorded_build() -> str | None:
    """
    Start the build of the plan site this clone's notes branch records.

    :return: What happened, ``None`` when no plan site lists this repository.
    :raises GitCommandFailed: If the notes branch cannot be read.
    """
    site = recorded_site(silence_limit=None)
    return None if site is None else start_build_in(site=site)


def start_build_in(*, site: SiteRepository) -> str:
    """
    Start the build of a plan site.

    :param site: The repository that builds it.
    :return: What happened.
    """
    attempt = BuildStart.attempt(site=site, client=GitHubRestClient())
    return attempt.describe(in_cloud_session=ClaudeCodeVariable.REMOTE.is_true())


@app.default
def start_build() -> BuildStartExitCode:
    """
    Start this clone's plan site build and print what happened.

    :return: :attr:`BuildStartExitCode.SUCCESS`, also when the build did not start: the notes were saved either way.
    """
    outcome = start_recorded_build()
    if outcome is None:
        logger.info("No plan site lists this repository, so no build was started.")
        return BuildStartExitCode.SUCCESS
    logger.info(outcome)
    return BuildStartExitCode.SUCCESS


@app.command(name="check-access")
def check_access() -> BuildStartExitCode:
    """
    Print how this session gets access to the site repository, and nothing when it
    already has it.

    :return: :attr:`BuildStartExitCode.SUCCESS`, also when the access is missing: the line
        printed is the answer; :attr:`BuildStartExitCode.PLAN_SITE_UNRESOLVED` when there is
        no site repository to reach.
    """
    site = recorded_site()
    if site is None:
        logger.info(NO_SITE_REPOSITORY)
        return BuildStartExitCode.PLAN_SITE_UNRESOLVED
    missing = SiteAccess(site=site).missing_access(
        client=GitHubRestClient(), in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
    )
    if missing is not None:
        logger.info(missing)
    return BuildStartExitCode.SUCCESS


if __name__ == "__main__":
    app()
