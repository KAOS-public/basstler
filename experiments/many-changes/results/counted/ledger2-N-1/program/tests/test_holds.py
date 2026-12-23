import pytest

from test_bank import accepted, refused, run, transfer
from test_history import entry, history


def hold(bank, amount, account="ann"):
    return run(bank, "hold", account, amount=amount)


def end(bank, do, number):
    return bank.handle({"do": do, "hold": number})


def available(bank, account="ann"):
    return run(bank, "available", account)


def holds(bank, account="ann", **fields):
    return run(bank, "holds", account, **fields)


def test_numbers_count_over_all_accounts(two_accounts):
    run(two_accounts, "deposit", "bob", amount=5)
    assert hold(two_accounts, 10) == accepted(hold=1)
    assert hold(two_accounts, 6, "bob") == refused("insufficient")
    assert hold(two_accounts, 5, "bob") == accepted(hold=2)
    end(two_accounts, "release", 2)
    assert hold(two_accounts, 1) == accepted(hold=3)


def test_hold_leaves_the_balance_but_not_the_money(bank):
    before = history(bank)
    hold(bank, 60)
    assert run(bank, "balance") == accepted(balance=100)
    assert history(bank) == before
    assert available(bank) == accepted(available=40)
    assert hold(bank, 41) == refused("insufficient")
    assert run(bank, "withdraw", amount=41) == refused("insufficient")
    assert transfer(bank, target="bank", amount=41) == refused("insufficient")
    assert run(bank, "withdraw", amount=40) == accepted(balance=60, left=0)


def test_holds_can_use_credit_and_limit_cannot_drop_below_them(bank):
    run(bank, "set_limit", limit=50)
    assert hold(bank, 150) == accepted(hold=1)
    assert available(bank) == accepted(available=0)
    assert run(bank, "set_limit", limit=49) == refused("insufficient")
    assert end(bank, "capture", 1) == accepted(left=0)
    assert run(bank, "balance") == accepted(balance=-50)


def test_fee_cannot_use_held_money(bank):
    bank.handle({"do": "set_fee", "kind": "withdraw", "rate": 5000})
    hold(bank, 40)
    assert run(bank, "withdraw", amount=41) == refused("insufficient")
    assert run(bank, "withdraw", amount=40) == accepted(balance=40, left=0)


def test_release_frees_the_money(bank):
    hold(bank, 100)
    assert end(bank, "release", 1) == accepted()
    assert available(bank) == accepted(available=100)
    assert holds(bank) == accepted(holds=[])


def test_capture_takes_the_money_without_fee(bank):
    bank.handle({"do": "set_fee", "kind": "withdraw", "rate": 5000})
    hold(bank, 100)
    assert end(bank, "capture", 1) == accepted(left=0)
    assert history(bank)["entries"][-1] == entry(2, "capture", -100, 0)
    assert history(bank, "bank") == accepted(entries=[])
    assert holds(bank) == accepted(holds=[])


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, -1, True, 1.0, "1", None, [1]])
def test_unknown_hold(bank, do, number):
    hold(bank, 10)
    assert end(bank, do, number) == refused("unknown_hold")
    assert available(bank) == accepted(available=90)


@pytest.mark.parametrize("first_end", ["release", "capture"])
@pytest.mark.parametrize("second_end", ["release", "capture"])
def test_ended_hold_is_unknown(bank, first_end, second_end):
    hold(bank, 10)
    end(bank, first_end, 1)
    assert end(bank, second_end, 1) == refused("unknown_hold")


def test_frozen_account(bank):
    run(bank, "freeze")
    assert hold(bank, 10) == accepted(hold=1)
    assert end(bank, "capture", 1) == refused("frozen")
    assert holds(bank) == accepted(holds=[{"hold": 1, "amount": 10}])
    assert end(bank, "release", 1) == accepted()


def test_list_is_highest_first_and_can_be_cut(bank):
    hold(bank, 10)
    hold(bank, 20)
    newest = {"hold": 2, "amount": 20}
    assert holds(bank) == accepted(holds=[newest, {"hold": 1, "amount": 10}])
    assert holds(bank, first=1) == accepted(holds=[newest])
    assert holds(bank, first=0) == refused("bad_amount")


def test_account_with_a_hold_cannot_be_closed(two_accounts):
    run(two_accounts, "set_limit", "bob", limit=10)
    hold(two_accounts, 10, "bob")
    assert run(two_accounts, "close", "bob") == refused("not_empty")
    end(two_accounts, "release", 1)
    assert run(two_accounts, "close", "bob") == accepted()


@pytest.mark.parametrize("do", ["hold", "holds", "available"])
def test_missing_and_closed_accounts(two_accounts, do):
    run(two_accounts, "close", "bob")
    assert run(two_accounts, do, "cat", amount=1) == refused("unknown_account")
    assert run(two_accounts, do, "bob", amount=1) == refused("closed")


def test_bad_amount_wins_over_unknown_account(bank):
    assert hold(bank, 0, "cat") == refused("bad_amount")


def test_bank_has_no_end_of_money(bank):
    assert hold(bank, 500, "bank") == accepted(hold=1)
    assert available(bank, "bank") == accepted(available=None)
    assert end(bank, "capture", 1) == accepted(left=None)
    assert run(bank, "balance", "bank") == accepted(balance=-500)


def test_audit_lists_only_the_changes(bank):
    hold(bank, 1)
    hold(bank, 1)
    end(bank, "release", 1)
    end(bank, "capture", 2)
    holds(bank)
    available(bank)
    commands = bank.handle({"do": "audit"})["commands"]
    assert commands[2:] == ["hold", "hold", "release", "capture"]
