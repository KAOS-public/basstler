import pytest

from booker.app import App


class Client:
    """Sends commands to a fresh program: client("book", room="a", ...)."""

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
        assert set(answer) == {"ok", "error"}
        return answer["error"]

    def room(self, name="blue", seats=4):
        return self.ok("add_room", room=name, seats=seats)

    def book(self, start, end, room="blue", person="ann", **more):
        return self.ok("book", room=room, start=start, end=end, person=person, **more)

    def book_error(self, start, end, room="blue", person="ann", **more):
        return self.error(
            "book", room=room, start=start, end=end, person=person, **more
        )

    def spans(self, do, **fields):
        """The (start, end) pairs of the list that a command answers."""
        (items,) = self.ok(do, **fields).values()
        return [(item["start"], item["end"]) for item in items]


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def blue(client):
    client.room()
    return client
