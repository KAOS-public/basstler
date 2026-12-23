import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from commands import answer  # noqa: E402
from hotel import Hotel  # noqa: E402


@pytest.fixture
def send():
    """Send a command to one fresh program state and return the answer."""
    hotel = Hotel()
    return lambda do, **fields: answer(hotel, {"do": do, **fields})


def refused(error):
    return {"ok": False, "error": error}


def move(send, start, end, booking=1, room="blue"):
    return send("move", booking=booking, room=room, start=start, end=end)


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=4)
    return send


def book(send, start, end, room="blue", person="ann", people=1):
    return send("book", room=room, start=start, end=end, person=person,
                people=people)


def numbers(send, room="blue"):
    """Return the numbers of the room's bookings, as listed."""
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def kinds(send):
    """Return kind and booking of every message to ann."""
    sent = send("messages", person="ann")["messages"]
    return [(m["kind"], m["booking"]) for m in sent]


@pytest.fixture
def two(blue):
    blue("add_room", room="red", seats=2)
    return blue
