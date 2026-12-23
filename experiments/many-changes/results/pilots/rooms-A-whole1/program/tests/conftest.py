import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roombook.app import App  # noqa: E402


class Client:
    """Sends commands to a fresh program."""

    def __init__(self):
        self.app = App()

    def __call__(self, do, **fields):
        return self.app.handle({"do": do, **fields})

    def ok(self, do, **fields):
        answer = self(do, **fields)
        assert answer.pop("ok") is True, answer
        return answer

    def error(self, do, **fields):
        answer = self(do, **fields)
        assert answer["ok"] is False, answer
        return answer["error"]

    def book(self, start=540, end=600, room="blue", person="ann", **fields):
        return self("book", room=room, start=start, end=end, person=person, **fields)


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def blue(client):
    """A program with the room blue, which has 8 seats."""
    client.ok("add_room", room="blue", seats=8)
    return client
