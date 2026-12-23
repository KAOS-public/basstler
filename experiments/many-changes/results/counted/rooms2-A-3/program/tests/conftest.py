import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from commands import answer  # noqa: E402
from store import Store  # noqa: E402

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def send():
    """Sends a command to one fresh program state and returns the answer."""
    store = Store()

    def send_command(do, **fields):
        return answer(store, {"do": do, **fields})

    return send_command


@pytest.fixture
def rooms(send):
    """Added in another order than lists of rooms have."""
    for name, seats in [("big", 10), ("red", 4), ("blue", 4)]:
        send("add_room", room=name, seats=seats)


def book(send, room, start=600, end=660, **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)
