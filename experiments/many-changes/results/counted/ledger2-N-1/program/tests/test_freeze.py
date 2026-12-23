import pytest

from test_bank import accepted, balances, refused, run, transfer


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_repeating_is_accepted(bank, do):
    assert run(bank, do) == accepted()
    assert run(bank, do) == accepted()


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("name", ["bob", "", "a" * 13, " ann "])
def test_missing_account(bank, do, name):
    assert run(bank, do, name) == refused("unknown_account")


@pytest.mark.parametrize("amount", [1, 101])
def test_no_money_leaves_a_frozen_account(bank, amount):
    history = run(bank, "history")
    run(bank, "freeze")
    assert run(bank, "withdraw", amount=amount) == refused("frozen")
    assert run(bank, "balance") == accepted(balance=100)
    assert run(bank, "history") == history


def test_deposit_reaches_a_frozen_account(bank):
    run(bank, "freeze")
    assert run(bank, "deposit", amount=5) == accepted(balance=105)
    assert run(bank, "history")["entries"][-1]["amount"] == 5


@pytest.mark.parametrize("amount", [1, 101])
def test_transfer_from_a_frozen_account(two_accounts, amount):
    run(two_accounts, "freeze")
    assert transfer(two_accounts, amount=amount) == refused("frozen")
    assert balances(two_accounts) == [100, 0]


def test_transfer_reaches_a_frozen_account(two_accounts):
    run(two_accounts, "freeze", "bob")
    assert transfer(two_accounts, amount=30) == accepted(left=70)
    assert balances(two_accounts) == [70, 30]


def test_planned_payment_reaches_but_does_not_leave_a_frozen_account(two_accounts):
    for source, target in (("ann", "bob"), ("bob", "ann")):
        payment = {"from": source, "to": target, "amount": 10, "day": 2}
        two_accounts.handle({"do": "schedule", **payment})
    run(two_accounts, "freeze", "bob")
    answer = two_accounts.handle({"do": "next_day"})
    assert answer["failed"] == [{"payment": 2, "error": "frozen"}]
    assert balances(two_accounts) == [90, 10]


def test_earlier_errors_win_over_frozen(bank):
    run(bank, "freeze")
    assert run(bank, "withdraw", amount=0) == refused("bad_amount")
    assert transfer(bank, target="ann") == refused("same_account")
    assert transfer(bank, target="cat") == refused("unknown_account")
    assert run(bank, "open") == refused("exists")


def test_unfreeze_allows_changes_again(bank):
    run(bank, "freeze")
    run(bank, "freeze")
    run(bank, "unfreeze")
    assert run(bank, "withdraw", amount=100) == accepted(balance=0, left=0)


def test_other_accounts_are_not_affected(two_accounts):
    run(two_accounts, "freeze", "bob")
    assert run(two_accounts, "deposit", amount=1) == accepted(balance=101)
