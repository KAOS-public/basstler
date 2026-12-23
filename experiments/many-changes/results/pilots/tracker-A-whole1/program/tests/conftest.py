import pytest

from tracker import Tracker


class Client:
    """Sends commands to a fresh tracker."""

    def __init__(self):
        self.tracker = Tracker()

    def send(self, do, **fields):
        return self.tracker.handle({"do": do, **fields})

    def ok(self, do, **fields):
        answer = self.send(do, **fields)
        assert answer.pop("ok") is True, answer
        return answer

    def refused(self, code, do, **fields):
        assert self.send(do, **fields) == {"ok": False, "error": code}

    def items(self, count):
        return [self.ok("create", title=f"Item {n}")["item"]
                for n in range(1, count + 1)]

    def show(self, item):
        return self.ok("show", item=item)

    def numbers(self, do="list", **fields):
        return [entry["item"] for entry in self.ok(do, **fields)["items"]]

    def changes(self, item):
        return [(e["field"], e["from"], e["to"])
                for e in self.ok("journal", item=item)["entries"]]


@pytest.fixture
def client():
    return Client()
