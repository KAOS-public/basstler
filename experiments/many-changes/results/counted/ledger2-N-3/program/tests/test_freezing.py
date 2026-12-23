import pytest

from test_accounts import (
    ask,
    assert_balances,
    balance_of,
    refused,
    transfer,
    withdrawn,
)

from bank import Bank

OK = {"ok": True}


@pytest.fixture
def bank():
    """ann is frozen with 100; bob is not, with 50."""
    bank = Bank()
    for name, amount in [("ann", 100), ("bob", 50)]:
        ask(bank, "open", name)
        ask(bank, "deposit", name, amount=amount)
    assert ask(bank, "freeze") == OK
    return bank


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_repeating_is_accepted(bank, do):
    assert ask(bank, do) == OK
    assert ask(bank, do) == OK


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("name", ["eve", " ann ", "", "a" * 13])
def test_unknown_account(bank, do, name):
    assert ask(bank, do, name) == refused("unknown_account")


@pytest.mark.parametrize(
    "command",
    [
        {"do": "withdraw", "account": "ann", "amount": 1},
        {"do": "withdraw", "account": "ann", "amount": 101},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 101},
    ],
)
def test_money_cannot_leave_a_frozen_account(bank, command):
    before = [ask(bank, "history", name) for name in ("ann", "bob")]
    assert bank.answer(command) == refused("frozen")
    assert_balances(bank, 100, 50)
    assert [ask(bank, "history", name) for name in ("ann", "bob")] == before


def test_deposit_reaches_a_frozen_account(bank):
    assert ask(bank, "deposit", amount=1) == balance_of(101)


def test_transfer_reaches_a_frozen_account(bank):
    assert transfer(bank, "bob", "ann", 10) == {"ok": True, "left": 40}
    assert_balances(bank, 110, 40)


def test_transfer_to_a_frozen_account_still_needs_money(bank):
    assert transfer(bank, "bob", "ann", 51) == refused("insufficient")


def test_fee_reaches_a_frozen_bank(bank):
    bank.answer({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    ask(bank, "freeze", "bank")
    assert ask(bank, "withdraw", "bob", amount=10) == withdrawn(39)
    assert ask(bank, "balance", "bank") == balance_of(1)


def test_planned_payment_reaches_a_frozen_account(bank):
    command = {"do": "schedule", "from": "bob", "to": "ann", "amount": 5, "day": 2}
    bank.answer(command)
    assert bank.answer({"do": "next_day"}) == {"ok": True, "day": 2, "failed": []}
    assert_balances(bank, 105, 45)


@pytest.mark.parametrize(
    "source, target, amount, error",
    [
        ("ann", "ann", 1, "same_account"),
        ("ann", "eve", 1, "unknown_account"),
        ("ann", "bob", 0, "bad_amount"),
    ],
)
def test_earlier_errors_win_over_frozen(bank, source, target, amount, error):
    assert transfer(bank, source, target, amount) == refused(error)


def test_everything_else_stays_possible(bank):
    assert ask(bank, "balance") == balance_of(100)
    assert len(ask(bank, "history")["entries"]) == 1
    assert ask(bank, "open") == refused("exists")
    assert ask(bank, "withdraw", "bob", amount=10) == withdrawn(40)


def test_unfreeze_allows_changes_again(bank):
    ask(bank, "freeze")
    assert ask(bank, "unfreeze") == OK
    assert ask(bank, "withdraw", amount=1) == withdrawn(99)
