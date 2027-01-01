"""
What a session start does for the stack: catch the default branch up.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.maintenance.default_branch_sync import (
    DefaultBranchReport,
    DefaultBranchSync,
)
from basstler.playbook.session_start import (
    ChangingStep,
    SessionStartPhase,
    StepReport,
)

# %% the step


@dataclass(frozen=True, kw_only=True)
class DefaultBranchCatchUp(ChangingStep):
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

    def prepare(self, *, project_root: Path) -> Callable[[], StepReport]:
        catching_up = DefaultBranchSync.prepare_checkout(
            project_root=project_root,
            github=ReaderWithoutCredential.client_from_environment_or_this(),
            has_fetched_notes=True,
        )
        return lambda: self.row_of(report=catching_up())

    @staticmethod
    def row_of(*, report: DefaultBranchReport) -> StepReport:
        """
        :param report: What the catching up did.
        :return: Its row, with what is left for the session to do listed below.
        """
        outcome, *rows = report.render().splitlines()
        return StepReport(line=outcome, details=tuple(row.strip() for row in rows))
