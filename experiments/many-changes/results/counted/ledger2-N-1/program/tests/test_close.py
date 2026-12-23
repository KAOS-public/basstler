import pytest

from test_accounts import accounts, entry, names, total
from test_bank import accepted, refused, run, transfer
from test_history import history


@pytest.fixture
def closed(two_accounts):
    """ann has 100 cents, bob is closed."""
    run(two_accounts, "close", "bob")
    return two_accounts


def test_close_an_empty_account(two_accounts):
    assert run(two_accounts, "close", "bob") == accepted()
    assert two_accounts.handle({"do": "audit"})["commands"][-1] == "close"


@pytest.mark.parametrize("do, amount", [("deposit", 1), ("withdraw", 105)])
def test_balance_must_be_zero(bank, do, amount):
    run(bank, "set_limit", limit=5)
    run(bank, do, amount=amount)
    assert run(bank, "close") == refused("not_empty")
    assert "ann" in names(bank)


def test_bank_cannot_be_closed(bank):
    assert run(bank, "close", "bank") == refused("reserved")
    run(bank, "withdraw", "bank", amount=1)
    run(bank, "freeze", "bank")
    assert run(bank, "close", "bank") == refused("reserved")


@pytest.mark.parametrize("name", ["cat", "", "a" * 13, " ann "])
def test_close_missing_account(bank, name):
    assert run(bank, "close", name) == refused("unknown_account")


def test_balance_and_history_still_answer(bank):
    run(bank, "withdraw", amount=100)
    before = history(bank)
    run(bank, "close")
    assert run(bank, "balance") == accepted(balance=0)
    assert history(bank) == before


@pytest.mark.parametrize(
    "do", ["deposit", "withdraw", "freeze", "unfreeze", "set_limit", "close"]
)
def test_other_commands_are_refused(closed, do):
    assert run(closed, do, "bob", amount=1, limit=1) == refused("closed")
    assert run(closed, "balance", "bob") == accepted(balance=0)


@pytest.mark.parametrize("source, target", [("ann", "bob"), ("bob", "ann")])
@pytest.mark.parametrize("frozen", [False, True])
def test_transfer_from_or_to_a_closed_account(two_accounts, source, target, frozen):
    if frozen:
        run(two_accounts, "freeze", "ann")
        run(two_accounts, "freeze", "bob")
    run(two_accounts, "close", "bob")
    assert transfer(two_accounts, source, target, 101) == refused("closed")
    assert run(two_accounts, "balance") == accepted(balance=100)


def test_earlier_errors_win_over_closed(closed):
    assert run(closed, "deposit", "bob", amount=0) == refused("bad_amount")
    assert transfer(closed, "bob", "cat") == refused("unknown_account")
    assert transfer(closed, "bob", "bob") == refused("same_account")


@pytest.mark.parametrize("name", ["bob", " bob "])
def test_name_stays_taken(closed, name):
    assert run(closed, "open", name) == refused("exists")


def test_frozen_empty_account_can_be_closed(two_accounts):
    run(two_accounts, "freeze", "bob")
    assert run(two_accounts, "close", "bob") == accepted()
    assert run(two_accounts, "deposit", "bob", amount=1) == refused("closed")


def test_frozen_account_with_money_is_not_empty(bank):
    run(bank, "freeze")
    assert run(bank, "close") == refused("not_empty")


def test_closed_account_is_not_listed(closed):
    expected = [entry("bank", 0), entry("ann", 100)]
    assert accounts(closed) == accepted(accounts=expected)
    assert accounts(closed, first=2) == accepted(accounts=expected)
    assert total(closed) == accepted(total=100)
