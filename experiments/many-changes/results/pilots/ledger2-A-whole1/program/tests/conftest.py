import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bank.engine import Engine  # noqa: E402


class Client:
    """Gives commands to one program: `client("deposit", account=...)`."""

    def __init__(self):
        self.engine = Engine()

    def __call__(self, do, **fields):
        return self.engine.handle({"do": do, **fields})

    def refused(self, do, **fields):
        answer = self(do, **fields)
        assert answer["ok"] is False, answer
        return answer["error"]

    def funded(self, name, amount=1000):
        self("open", account=name)
        if amount:
            self("deposit", account=name, amount=amount)

    def balance(self, name):
        return self("balance", account=name)["balance"]


@pytest.fixture
def bank():
    return Client()


@pytest.fixture
def two(bank):
    """A program with ann (1000) and bob (empty)."""
    bank.funded("ann")
    bank.funded("bob", 0)
    return bank
