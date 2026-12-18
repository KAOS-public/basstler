"""
Turn-end steps a project's playbook module declares, which cannot reach what they act
on.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.playbook.turn_end import (
    ContinuedTurn,
    EndingTurn,
    LaterStepsHeld,
    TurnEndPhase,
    TurnEndStep,
)

# %% the steps


@dataclass(frozen=True)
class UnreachablePullRequestReview(TurnEndStep):
    """
    Reviews a pull request it cannot reach, saying when in its error, and keeps the turn
    going once when it fails.
    """

    @classproperty
    def phase(cls) -> TurnEndPhase:
        return TurnEndPhase.CHANGE_THE_WORK

    @classproperty
    def failure_keeps_turn_going(cls) -> bool:
        return True

    def run(
        self, project_root: Path, turn: EndingTurn
    ) -> ContinuedTurn | LaterStepsHeld | None:
        raise ConnectionError(f"no pull request at {time.time_ns()} ns")
