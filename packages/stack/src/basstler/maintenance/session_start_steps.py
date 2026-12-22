"""
What a session start does for the stack: catch the default branch up.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.maintenance.default_branch_sync import DefaultBranchSync
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)

# %% the step


@dataclass(frozen=True)
class DefaultBranchCatchUp(SessionStartStep):
    """
    Fast-forwards the default branch every session starts from, and the fork's copy of
    it, to the upstream.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "default branch"

    def run(self, project_root: Path) -> StepReport:
        report = DefaultBranchSync.catch_up_checkout(
            project_root, ReaderWithoutCredential.client_from_environment_or_this()
        )
        outcome, *rows = report.render().splitlines()
        return StepReport(outcome, tuple(row.strip() for row in rows))
