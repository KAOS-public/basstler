import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from bank import Bank


@pytest.fixture
def bank():
    """A bank where ann has 100 cents."""
    bank = Bank()
    bank.handle({"do": "open", "account": "ann"})
    bank.handle({"do": "deposit", "account": "ann", "amount": 100})
    return bank


@pytest.fixture
def two_accounts(bank):
    """ann has 100 cents, bob has none."""
    bank.handle({"do": "open", "account": "bob"})
    return bank
