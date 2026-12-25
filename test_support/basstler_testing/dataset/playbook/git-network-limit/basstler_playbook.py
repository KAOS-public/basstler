"""
A project's playbook declaring one session-start check, which says how long a git
network command may take in all.
"""

from __future__ import annotations

from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)


class GitNetworkLimitCheck(SessionStartStep):
    """
    Reports the total limit of the runner a session-start step builds.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "git network limit"

    def run(self, *, project_root: Path) -> StepReport:
        git = GitCommandRunner.build_with_network_timeout(
            working_directory=project_root
        )
        return StepReport(line=str(git.network_time_limit))


BASSTLER_PLAYBOOK = Playbook(components=(GitNetworkLimitCheck(),))
"""
The playbook the project runs basstler with.
"""
