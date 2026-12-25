from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    OPEN = "open"


@dataclass
class Ticket:
    number: int

    def text(self):
        return f"{self.number}"


def shown(ticket):
    return f"#{ticket.number}"
