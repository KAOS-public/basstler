"""
What a session start does for the setup: say whether the plugin updates itself.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.basstler_project import BasstlerProject
from basstler.github.release_version import PublishedReleases, ReleaseVersion
from basstler.package_map import Distribution
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.plugin_root import PluginRoot
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.plugin_updates import PluginInstallation

# %% the step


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
        published = PublishedReleases(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=project_root
            ),
            remote=SetupBasstlerVariable.REPOSITORY_URL.read()
            or BasstlerProject.repository.clone_url,
        )
        return StepReport(
            line=installation.update_status(
                running=running, latest=published.latest_if_reachable()
            ).detail
        )
