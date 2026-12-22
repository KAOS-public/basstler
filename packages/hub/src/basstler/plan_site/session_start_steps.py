"""
What a session start does for the plan site: keep the one served on this computer and
the workflow building the published one at the release the session runs, and say how to
reach the repository that workflow is in.
"""

from __future__ import annotations

import sys
from abc import ABC
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubAttemptClient, GitHubRestClient
from basstler.locations import ClaudeCodeVariable
from basstler.plan_site import local_commands, site_workflow_refresh
from basstler.plan_site.build_start import SiteAccess, recorded_site
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.plan_site.local_commands import LocalSiteCommand, ServiceMove
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.recorded_call import RecordedCall
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.site_workflow_refresh import SiteWorkflowRefresh
from basstler.playbook.session_start import (
    ChangingStep,
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.program_call import HasCommand, ProgramCall
from basstler.shell_configuration import FetchedBranchReference

# %% the row


class LocalServiceLine(StrEnum):
    """
    What the local service row says beside the move's own output.
    """

    MOVE_FAILED = (
        "could not move the local site's service onto this release ({error}) - run: "
        "{retry_command}"
    )
    """
    The move failed, so the service may serve an older release or not run.
    """


# %% the site served on this computer


@dataclass(frozen=True, kw_only=True)
class LocalServiceUpdate(HasCommand, SessionStartStep):
    """
    Moves the local site's service, where one is installed, onto the session's release.

    The move restarts the service, so it runs where neither the deadline nor the end of
    the session start cuts it short.
    """

    command: ProgramCall = field(
        default_factory=lambda: ProgramCall(
            program=sys.executable,
            arguments=("-m", local_commands.__name__, LocalSiteCommand.UPDATE_SERVICE),
        )
    )
    """
    The command that makes the move and prints what it did.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "local service"

    @classproperty
    def retry_command(cls) -> str:
        """
        :attr:`SessionStartStep.retry_command`, of the move.
        """
        return (
            f'"${{{SiteBasstlerVariable.PYTHON}}}" -m {local_commands.__name__} '
            f"{LocalSiteCommand.UPDATE_SERVICE}"
        )

    def run(self, *, project_root: Path) -> StepReport | None:
        if ServiceMove.pending() is None:
            return None
        with TemporaryDirectory() as directory:
            record = RecordedCall(
                command=self.command, record_path=Path(directory) / "move.json"
            ).run_outliving_this_process()
        moved = record.output.strip()
        if record.exit_code == 0:
            # Another session may have made the move meanwhile, which prints nothing.
            return StepReport(line=moved) if moved else None
        *_, error = ("", *(record.error_output or record.output).strip().splitlines())
        return StepReport(
            line=LocalServiceLine.MOVE_FAILED.format(
                error=error, retry_command=self.retry_command
            )
        )


# %% the repository the published site is built in


@dataclass(frozen=True, kw_only=True)
class SiteRepositoryStep(SessionStartStep, ABC):
    """
    A step about the repository the published site is built in, which has nothing to say
    where the notes list no plan site.
    """

    @staticmethod
    def read_site(*, project_root: Path) -> SiteRepository | None:
        """
        :param project_root: The checkout the session works in.
        :return: The site repository the notes record, read from their remote only where
            the notes this session start fetched hold a hub file.
        """
        hub_file = GitCommandRunner(working_directory=project_root).file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES.value,
            path=SiteProjectLocation.PLAN_HUB,
        )
        return None if hub_file is None else recorded_site()


@dataclass(frozen=True, kw_only=True)
class SiteAccessCheck(SiteRepositoryStep):
    """
    Says how this session gets the access a plan save needs to start the site's build,
    before the first save.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Reads the site repository.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "site access"

    def run(self, *, project_root: Path) -> StepReport | None:
        site = self.read_site(project_root=project_root)
        if site is None:
            return None
        missing = SiteAccess(site=site).missing_access(
            client=self.client, in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
        )
        return None if missing is None else StepReport.from_text(text=missing)


@dataclass(frozen=True, kw_only=True)
class SiteWorkflowUpdate(SiteRepositoryStep, ChangingStep):
    """
    Writes the site workflow as this release writes it in place of an older one, which
    may call basstler's build where it no longer lives.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "site workflow"

    @classproperty
    def retry_command(cls) -> str:
        """
        :attr:`SessionStartStep.retry_command`, of the refresh.
        """
        return (
            f'"${{{SiteBasstlerVariable.PYTHON}}}" -m {site_workflow_refresh.__name__}'
        )

    def prepare(self, *, project_root: Path) -> Callable[[], StepReport | None]:
        site = self.read_site(project_root=project_root)
        write = None if site is None else SiteWorkflowRefresh(site=site).prepare()
        if write is None:
            return lambda: None
        return lambda: StepReport(line=write())
