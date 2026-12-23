import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from bank.session import Session  # noqa: E402


class Client:
    """Short forms for giving commands to a fresh program."""

    def __init__(self):
        self.session = Session()

    def __call__(self, do, **fields):
        if "from_" in fields:
            fields["from"] = fields.pop("from_")
        return self.session.execute({"do": do, **fields})

    def ok(self, do, **fields):
        answer = self(do, **fields)
        assert answer.pop("ok"), answer
        return answer

    def error(self, do, **fields):
        answer = self(do, **fields)
        assert not answer["ok"], answer
        return answer["error"]

    def fund(self, name, amount=0):
        self.ok("open", account=name)
        if amount:
            self.ok("deposit", account=name, amount=amount)

    def balance(self, name):
        return self.ok("balance", account=name)["balance"]

    def moves(self, name):
        entries = self.ok("history", account=name)["entries"]
        return [(e["number"], e["kind"], e["amount"]) for e in entries]


@pytest.fixture
def bank():
    return Client()


@pytest.fixture
def ann(bank):
    """A program with ann (1000) and bob (0)."""
    bank.fund("ann", 1000)
    bank.fund("bob")
    return bank
