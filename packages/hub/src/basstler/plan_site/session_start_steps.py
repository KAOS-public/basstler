"""
What a session start does for the plan site: keep the one served on this computer at the
release the session runs.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory

from basstler.class_property import classproperty
from basstler.plan_site import local_commands
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.plan_site.local_commands import LocalSiteCommand, ServiceMove
from basstler.plan_site.recorded_call import RecordedCall
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.program_call import HasCommand, ProgramCall

# %% the row


class LocalServiceLine(StrEnum):
    """
    What the local service row says beside the move's own output.
    """

    MOVE_FAILED = (
        "could not move the local site's service onto this release ({error}) - run: "
        f'"${{{{{SiteBasstlerVariable.PYTHON}}}}}" -m {local_commands.__name__} '
        f"{LocalSiteCommand.UPDATE_SERVICE}"
    )
    """
    The move failed, so the service may serve an older release or not run.
    """


# %% the step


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
        return StepReport(line=LocalServiceLine.MOVE_FAILED.format(error=error))
