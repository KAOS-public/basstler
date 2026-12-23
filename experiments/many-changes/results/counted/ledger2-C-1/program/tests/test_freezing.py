import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bank import Bank  # noqa: E402
from checks import Refused  # noqa: E402


def frozen_bank():
    bank = Bank()
    bank.answer({"do": "open", "account": "ann"})
    bank.answer({"do": "freeze", "account": "ann"})
    return bank


def test_the_one_way_to_change_a_balance_refuses_to_take_from_a_frozen_account():
    bank = frozen_bank()
    with pytest.raises(Refused, match="frozen"):
        bank._change("ann", -1)
    assert bank.balances["ann"] == 0
    assert bank.histories["ann"] == []
    assert bank.last_number == 0


def test_the_one_way_to_change_a_balance_adds_to_a_frozen_account():
    bank = frozen_bank()
    bank._change("ann", 1, "deposit")
    assert bank.balances["ann"] == 1


def test_a_change_of_zero_is_no_change_and_is_not_refused():
    frozen_bank()._change("ann", 0)
