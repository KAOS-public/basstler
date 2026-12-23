import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from booker.desk import Desk  # noqa: E402


class Client:
    """Sends commands to a fresh desk."""

    def __init__(self):
        self.desk = Desk()

    def __call__(self, do, **values):
        return self.desk.answer({"do": do, **values})

    def room(self, name="blue", seats=8):
        assert self("add_room", room=name, seats=seats)["ok"]

    def book(self, start=540, end=600, room="blue", person="ann", **values):
        return self("book", room=room, start=start, end=end, person=person, **values)

    def error(self, do, **values):
        return self(do, **values).get("error")

    def numbers(self, room="blue"):
        return [b["booking"] for b in self("bookings", room=room)["bookings"]]

    def kinds(self, person="ann"):
        return [m["kind"] for m in self("messages", person=person)["messages"]]


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def blue(client):
    """A desk with one room, blue, of 8 seats."""
    client.room()
    return client
