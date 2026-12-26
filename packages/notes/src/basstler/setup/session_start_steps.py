"""
What a session start does for the setup: say whether the plugin updates itself, and what
is left to set up.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.github.release_version import ReleaseVersion
from basstler.locations import BasstlerVariable
from basstler.package_map import Distribution
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.plugin_root import PluginRoot
from basstler.setup.inspection import SetupInspection
from basstler.setup.locations import SetupPluginLocation
from basstler.setup.plugin_updates import PluginInstallation
from basstler.setup.report import CheckStatus

# %% the plugin's updates


@dataclass(frozen=True, kw_only=True)
class PluginUpdatesReport(SessionStartStep):
    """
    Says whether Claude Code updates the running plugin and whether a newer release is
    out, and records the plugin for what runs without a session.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "plugin updates"

    def run(self, *, project_root: Path) -> StepReport:
        installation = PluginInstallation.from_session(
            plugin_root=PluginRoot.locate(environment=os.environ).directory,
            project_root=project_root,
        )
        running = ReleaseVersion.installed(distribution=Distribution.NOTES)
        installation.record(running=running)
        return StepReport(
            line=installation.update_status(
                running=running,
                latest=installation.published_releases().latest_if_reachable(),
            ).detail
        )


# %% the setup verdict


@dataclass(frozen=True, kw_only=True)
class SetupVerdict(SessionStartStep):
    """
    Lists the setup checks whose finding is left to the user.
    """

    time_limit_seconds: float = 20.0
    """
    How long the checks are waited for, as the session waits for them.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "setup"

    @classproperty
    def retry_command(cls) -> str:
        """
        :attr:`SessionStartStep.retry_command`, printing every check's row.
        """
        return (
            f'"${{{BasstlerVariable.PLUGIN_ROOT}}}/'
            f'{SetupPluginLocation.SETUP_CHECK_SCRIPT.as_posix()}"'
        )

    @classproperty
    def outlasts_deadline(cls) -> bool:
        """
        :attr:`SessionStartStep.outlasts_deadline`, as the checks have a time limit of
        their own, at which only the ones without an answer are given up.
        """
        return True

    def run(self, *, project_root: Path) -> StepReport:
        listed = tuple(
            StepReport.printable(text=finding.summary_line)
            for finding in SetupInspection.from_project(
                project_root=project_root,
                has_fetched_notes=True,
                time_limit_seconds=self.time_limit_seconds,
            ).findings()
            if finding.result.status in CheckStatus.left_to_the_user
        )
        if not listed:
            return StepReport(line="ok")
        return StepReport(
            line=f"{len(listed)} check(s) need setup or could not be verified - run "
            "/setup-personal-notes:",
            details=listed,
        )
