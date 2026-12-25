from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    OPEN = "open"
    LATE = "late"


@dataclass
class Ticket:
    number: int
    title: str = ""

    def text(self, long=False):
        return f"{self.number} {self.title}" if long else f"{self.number}"


def shown(ticket, mark="#"):
    return f"{mark}{ticket.number}"
