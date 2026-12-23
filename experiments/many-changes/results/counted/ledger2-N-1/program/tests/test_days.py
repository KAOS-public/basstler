import pytest

# ann and bob, with the helpers of the basic tests.
from test_bank import accepted, refused, run, transfer


def daily(bank, amount, account="ann"):
    return run(bank, "set_daily_limit", account, amount=amount)


def next_day(bank):
    return bank.handle({"do": "next_day"})


def withdraw(bank, amount):
    return run(bank, "withdraw", amount=amount)


def test_days_are_counted_from_one(bank):
    assert next_day(bank) == accepted(day=2, failed=[])
    assert next_day(bank) == accepted(day=3, failed=[])


def test_entries_carry_their_day(bank):
    next_day(bank)
    withdraw(bank, 1)
    assert [e["day"] for e in run(bank, "history")["entries"]] == [1, 2]


def test_answers_the_limit_valid_until_then(bank):
    assert daily(bank, 10) == accepted(before=None)
    assert daily(bank, 0) == accepted(before=10)
    assert daily(bank, None) == accepted(before=0)
    assert withdraw(bank, 100)["ok"]


def test_limit_holds_for_one_day(bank):
    daily(bank, 30)
    assert withdraw(bank, 20)["ok"]
    assert withdraw(bank, 11) == refused("over_daily_limit")
    assert withdraw(bank, 10) == accepted(balance=70, left=70)
    next_day(bank)
    assert withdraw(bank, 30)["ok"]


def test_money_that_left_before_the_limit_was_set_counts(two_accounts):
    transfer(two_accounts, amount=40)
    daily(two_accounts, 30)
    assert withdraw(two_accounts, 1) == refused("over_daily_limit")
    assert run(two_accounts, "deposit", amount=50)["ok"]
    assert transfer(two_accounts, amount=1) == refused("over_daily_limit")
    assert transfer(two_accounts, "bob", "ann", 40)["ok"]


def test_capture_counts_but_hold_does_not(bank):
    daily(bank, 30)
    run(bank, "hold", amount=40)
    assert run(bank, "capture", hold=1) == refused("over_daily_limit")
    assert run(bank, "available") == accepted(available=60)
    daily(bank, 40)
    assert run(bank, "capture", hold=1)["ok"]
    assert withdraw(bank, 1) == refused("over_daily_limit")


def test_fees_do_not_count(bank):
    bank.handle({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    daily(bank, 50)
    assert withdraw(bank, 40) == accepted(balance=56, left=56)
    assert withdraw(bank, 10)["ok"]


def test_stands_after_frozen_and_before_insufficient(bank):
    daily(bank, 0)
    assert withdraw(bank, 101) == refused("over_daily_limit")
    run(bank, "freeze")
    assert withdraw(bank, 101) == refused("frozen")


@pytest.mark.parametrize("amount", [-1, 1.0, True, "5"])
def test_bad_amount_wins_over_unknown_account(bank, amount):
    assert daily(bank, amount, "bob") == refused("bad_amount")


def test_accounts_that_cannot_have_a_limit(bank):
    assert daily(bank, 1, "bob") == refused("unknown_account")
    assert daily(bank, 1, "bank") == refused("reserved")
    run(bank, "open", "bob")
    run(bank, "close", "bob")
    assert daily(bank, 1, "bob") == refused("closed")


def test_undo_gives_back_day_limit_and_room(bank):
    daily(bank, 30)
    withdraw(bank, 30)
    next_day(bank)
    run(bank, "undo")
    assert withdraw(bank, 1) == refused("over_daily_limit")
    run(bank, "undo")
    assert withdraw(bank, 30)["ok"]
    run(bank, "undo")
    run(bank, "undo")
    assert daily(bank, 5) == accepted(before=None)
    assert next_day(bank) == accepted(day=2, failed=[])


def test_refused_batch_changes_no_day_and_uses_no_room(bank):
    daily(bank, 30)
    commands = [
        {"do": "next_day"},
        {"do": "withdraw", "account": "ann", "amount": 30},
        {"do": "withdraw", "account": "ann", "amount": 1},
    ]
    answer = bank.handle({"do": "batch", "commands": commands})
    assert answer == {**refused("over_daily_limit"), "at": 2}
    assert withdraw(bank, 30)["ok"]
    assert next_day(bank) == accepted(day=2, failed=[])
