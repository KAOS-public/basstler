"""
The turn-end step that starts the session a finished stage of an agentic loop asked for,
once no other step changes the pull request any more.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.plan.agentic_loop.session_start import SessionStarter
from basstler.plan.agentic_loop.stage import PendingSessions
from basstler.playbook.turn_end import (
    ContinuedTurn,
    EndingTurn,
    LaterStepsHeld,
    TurnEndPhase,
    TurnEndStep,
)


@dataclass(frozen=True, kw_only=True)
class NextSessionStartStep(TurnEndStep):
    """
    Starts the session a finished stage recorded for the checked-out branch, once no
    agent of the turn is still at work; a failure to start raises.
    """

    @classproperty
    def phase(cls) -> TurnEndPhase:
        return TurnEndPhase.ACT_ON_PUSHED_WORK

    def run(
        self, *, project_root: Path, turn: EndingTurn
    ) -> ContinuedTurn | LaterStepsHeld | None:
        if turn.awaits_subagent:
            return None
        git = GitCommandRunner(working_directory=project_root)
        session = PendingSessions(git=git).take()
        if session is None:
            return None
        return SessionStarter.for_this_machine(git=git).start(session=session)
