import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tracker.engine import Tracker  # noqa: E402


class Client:
    def __init__(self):
        self.tracker = Tracker()

    def __call__(self, do, **fields):
        return self.tracker.handle({"do": do, **fields})

    def ok(self, do, **fields):
        answer = self(do, **fields)
        assert answer.pop("ok"), answer
        return answer

    def error(self, do, **fields):
        answer = self(do, **fields)
        assert not answer["ok"], answer
        return answer["error"]

    def make(self, count=1):
        return [self.ok("create", title=f"T{i}")["item"] for i in range(count)]


@pytest.fixture
def run():
    return Client()
