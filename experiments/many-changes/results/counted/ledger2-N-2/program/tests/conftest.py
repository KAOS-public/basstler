import pytest

from bank import Bank
from helpers import ok


@pytest.fixture
def bank():
    """ann has 500; bob is empty."""
    bank = Bank()
    ok(bank, "open", account="ann")
    ok(bank, "open", account="bob")
    ok(bank, "deposit", account="ann", amount=500)
    return bank
