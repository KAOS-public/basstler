import pytest

# ann and bob, with the helpers of the basic tests.
from test_bank import accepted, balances, refused, run, transfer


def set_limit(bank, limit, account="ann"):
    return run(bank, "set_limit", account, limit=limit)


def test_answers_the_limit_valid_until_then(bank):
    assert set_limit(bank, 300) == accepted(before=0)
    assert set_limit(bank, 50) == accepted(before=300)
    assert set_limit(bank, 0) == accepted(before=50)


def test_withdraw_down_to_the_limit_and_no_further(bank):
    set_limit(bank, 300)
    assert run(bank, "withdraw", amount=150) == accepted(balance=-50, left=250)
    assert run(bank, "withdraw", amount=251) == refused("insufficient")
    assert run(bank, "withdraw", amount=250) == accepted(balance=-300, left=0)
    assert run(bank, "history")["entries"][-1]["balance"] == -300


def test_transfer_can_use_the_credit_of_the_source_only(two_accounts):
    set_limit(two_accounts, 300)
    assert transfer(two_accounts, amount=401) == refused("insufficient")
    assert transfer(two_accounts, amount=150) == accepted(left=250)
    assert balances(two_accounts) == [-50, 150]
    assert transfer(two_accounts, "bob", "ann", 151) == refused("insufficient")


def test_negative_balance_can_be_paid_back(bank):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=400)
    assert run(bank, "deposit", amount=1) == accepted(balance=-299)


def test_limit_cannot_be_lowered_below_what_is_used(bank):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=150)
    assert set_limit(bank, 49) == refused("insufficient")
    assert set_limit(bank, 50) == accepted(before=300)
    assert run(bank, "withdraw", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None])
@pytest.mark.parametrize("account", ["ann", "bob"])
def test_bad_limit_wins_over_unknown_account(bank, limit, account):
    assert set_limit(bank, limit, account) == refused("bad_amount")
    assert set_limit(bank, 0) == accepted(before=0)


@pytest.mark.parametrize("name", ["bob", "", "a" * 13, " ann "])
def test_missing_account(bank, name):
    assert set_limit(bank, 1, name) == refused("unknown_account")


def test_frozen_account_can_be_given_a_limit(bank):
    run(bank, "freeze")
    history = run(bank, "history")
    assert set_limit(bank, 300) == accepted(before=0)
    assert run(bank, "history") == history
    assert run(bank, "withdraw", amount=401) == refused("frozen")


def test_limit_belongs_to_one_account(two_accounts):
    set_limit(two_accounts, 300)
    assert run(two_accounts, "withdraw", "bob", amount=1) == refused("insufficient")
