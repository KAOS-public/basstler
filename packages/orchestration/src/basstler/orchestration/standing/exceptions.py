"""
The ways working out an orchestrator's standing can be refused.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

# %% the transcript


@dataclass(kw_only=True)
class OrchestratorTranscriptNotFound(DataclassException, FileNotFoundError):
    """
    Raised when no transcript of the running session is kept.
    """

    session_identifier: str | None
    """
    The running session's identifier, ``None`` outside a session.
    """

    def error_message(self) -> str:
        return f"no transcript of session {self.session_identifier} was found"

    def suggest_correction(self) -> str:
        return "run the command inside the orchestrator's own Claude Code session"


# %% the answers


@dataclass(kw_only=True)
class AnswerNotShown(DataclassException, ValueError):
    """
    Raised when an answer is confirmed as handled that was never printed.
    """

    board: str
    """
    The board named.
    """

    reference: str
    """
    What the answer was named by.
    """

    def error_message(self) -> str:
        return f"no answer {self.reference!r} on {self.board!r} was shown"

    def suggest_correction(self) -> str:
        return "print the standing first and copy the item with its mark, as in item:1a2b3c4d"
