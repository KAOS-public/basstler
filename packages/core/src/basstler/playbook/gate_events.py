"""
What the gates checking tool calls did in each session, so their behaviour can be counted
over time.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from uuid import UUID

import pydantic

from basstler.json_model import ValidatedJSONModel
from basstler.locations import SessionStateLocation
from basstler.playbook.session_state import SessionState
from basstler.text_file import UTF_8, TextFile


class GateOutcome(StrEnum):
    """
    What a gate did that is worth counting.
    """

    REFUSED = "refused"
    """
    It refused a tool call.
    """

    BROKE = "broke"
    """
    It raised, and the call went through unchecked.
    """


class GateEvent(ValidatedJSONModel):
    """
    One refusal or breakage; the call itself is left out, since it may hold a secret.
    """

    gate: str
    """
    The gate's class name.
    """

    outcome: GateOutcome
    """
    What it did.
    """

    happened_at: pydantic.AwareDatetime
    """
    When it did.
    """

    cause: str | None = None
    """
    The error's type, for a gate that broke.
    """


@dataclass(frozen=True)
class GateCount:
    """
    How often one gate refused and broke.
    """

    gate: str
    """
    The gate's class name.
    """

    refusals: int
    """
    The tool calls it refused.
    """

    breakages: int
    """
    The tool calls it let through because it raised.
    """

    @property
    def description(self) -> str:
        """
        The count in one line.
        """
        return f"{self.gate}: refused {self.refusals}, broke {self.breakages}"


@dataclass(frozen=True)
class GateEventLog:
    """
    The gate events of one session.
    """

    session: SessionState
    """
    The session.
    """

    @property
    def path(self) -> Path:
        """
        The file holding them, whether or not it exists.
        """
        return self.session.path_of(SessionStateLocation.GATE_EVENTS)

    def append(self, event: GateEvent) -> None:
        """
        Add *event* at the end, whole even when hooks of one session run at once.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding=UTF_8, newline="\n") as log:
            log.write(f"{json.dumps(event.to_json())}\n")

    def events(self) -> tuple[GateEvent, ...]:
        """
        :return: Every event of the session, in order.
        """
        if not self.path.is_file():
            return ()
        return tuple(
            GateEvent.from_json(json.loads(line))
            for line in TextFile(self.path).read().splitlines()
        )

    @classmethod
    def counts_in(cls, sessions_directory: Path) -> tuple[GateCount, ...]:
        """
        :param sessions_directory: The directory holding every session's state.
        :return: The count of each gate with an event in any session, by name.
        """
        occurrences = Counter(
            (event.gate, event.outcome)
            for path in sessions_directory.glob(f"*/{SessionStateLocation.GATE_EVENTS}")
            for event in cls(
                SessionState(UUID(path.parent.name), sessions_directory)
            ).events()
        )
        return tuple(
            GateCount(
                gate,
                refusals=occurrences[gate, GateOutcome.REFUSED],
                breakages=occurrences[gate, GateOutcome.BROKE],
            )
            for gate in sorted({gate for gate, _ in occurrences})
        )
