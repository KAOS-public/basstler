import pytest

from bank import Bank
from protocol import answer


@pytest.fixture
def ask():
    """Sends requests to one new bank."""
    bank = Bank()

    def ask(do, **fields):
        return answer(bank, {"do": do, **fields})

    return ask


@pytest.fixture
def ask_ann(ask):
    """Like `ask`, for requests that are about Ann unless they say otherwise."""

    def ask_ann(do, account="ann", **fields):
        return ask(do, account=account, **fields)

    return ask_ann
