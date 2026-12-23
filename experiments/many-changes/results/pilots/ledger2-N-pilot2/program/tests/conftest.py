import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from session import Session


@pytest.fixture
def run():
    session = Session()

    def send(do, **fields):
        return session.answer({"do": do, **fields})

    return send


@pytest.fixture
def busy(run):
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    run("withdraw", account="ann", amount=200)
    run("transfer", **{"from": "ann", "to": "bob", "amount": 100})
    return run


@pytest.fixture
def ann(run):
    """ann holds 500; bob is empty."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    return run
