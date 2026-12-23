import pytest

from bank import Bank
from helpers import ask, ok


@pytest.fixture
def bank():
    bank = Bank()
    ok(bank, "open", account="ann")
    ok(bank, "open", account="bob")
    ok(bank, "deposit", account="ann", amount=1000)
    return bank


def refused(bank, code, do, **fields):
    assert ask(bank, do, **fields) == {"ok": False, "error": code}


def limit(bank, amount, account="ann"):
    return ok(bank, "set_daily_limit", account=account, amount=amount)


def withdraw(bank, amount):
    return ask(bank, "withdraw", account="ann", amount=amount)


def days_of(bank, account="ann"):
    return [entry["day"] for entry in ok(bank, "history", account=account)["entries"]]


OVER = {"ok": False, "error": "over_daily_limit"}


def test_next_day_counts_from_1(bank):
    assert ok(bank, "next_day") == {"day": 2, "failed": []}
    assert ok(bank, "next_day") == {"day": 3, "failed": []}


def test_history_has_the_day_of_writing(bank):
    ok(bank, "next_day")
    ok(bank, "transfer", amount=1, **{"from": "ann", "to": "bob"})
    assert days_of(bank) == [1, 2]
    assert days_of(bank, "bob") == [2]


def test_set_daily_limit_answers_before(bank):
    assert limit(bank, 100) == {"before": None}
    assert limit(bank, 0) == {"before": 100}
    assert limit(bank, None) == {"before": 0}
    assert withdraw(bank, 500)["ok"]


@pytest.mark.parametrize("amount", [-1, 1.0, True, "1"])
def test_bad_daily_limit(bank, amount):
    refused(bank, "bad_amount", "set_daily_limit", account="nobody", amount=amount)


def test_which_accounts_take_a_daily_limit(bank):
    refused(bank, "unknown_account", "set_daily_limit", account="eve", amount=1)
    refused(bank, "reserved", "set_daily_limit", account="bank", amount=None)
    ok(bank, "close", account="bob")
    refused(bank, "closed", "set_daily_limit", account="bob", amount=1)
    ok(bank, "freeze", account="ann")
    limit(bank, 1)


def test_limit_counts_the_whole_day_and_starts_again(bank):
    withdraw(bank, 60)
    limit(bank, 100)
    ok(bank, "transfer", amount=40, **{"from": "ann", "to": "bob"})
    assert withdraw(bank, 1) == OVER
    ok(bank, "next_day")
    assert withdraw(bank, 101) == OVER
    assert withdraw(bank, 100)["ok"]


def test_incoming_money_gives_nothing_back(bank):
    limit(bank, 100)
    withdraw(bank, 100)
    ok(bank, "deposit", account="ann", amount=100)
    assert withdraw(bank, 1) == OVER


def test_fees_do_not_count(bank):
    ok(bank, "set_fee", kind="withdraw", rate=1000)
    limit(bank, 100)
    assert withdraw(bank, 50)["ok"]
    assert withdraw(bank, 50)["ok"]


def test_left_and_available_ignore_the_daily_limit(bank):
    limit(bank, 100)
    assert withdraw(bank, 100)["left"] == 900
    assert ok(bank, "available", account="ann") == {"available": 900}


def test_order_of_errors(bank):
    limit(bank, 10)
    assert withdraw(bank, 5000) == OVER
    ok(bank, "freeze", account="ann")
    assert withdraw(bank, 5000)["error"] == "frozen"


def test_refused_transfer_changes_and_counts_nothing(bank):
    limit(bank, 100)
    transfer = {"from": "ann", "to": "bob"}
    refused(bank, "over_daily_limit", "transfer", amount=101, **transfer)
    assert ok(bank, "balance", account="bob") == {"balance": 0}
    ok(bank, "transfer", amount=100, **transfer)


def test_capture_counts_and_keeps_a_refused_hold(bank):
    limit(bank, 100)
    ok(bank, "hold", account="ann", amount=150)
    refused(bank, "over_daily_limit", "capture", hold=1)
    assert ok(bank, "holds", account="ann") == {"holds": [{"hold": 1, "amount": 150}]}
    ok(bank, "next_day")
    limit(bank, 150)
    ok(bank, "capture", hold=1)
    assert withdraw(bank, 1) == OVER


def test_undo_takes_back_days_limits_and_spending(bank):
    limit(bank, 100)
    withdraw(bank, 100)
    ok(bank, "next_day")
    ok(bank, "undo")
    assert withdraw(bank, 1) == OVER
    ok(bank, "undo")
    assert withdraw(bank, 100)["ok"]
    ok(bank, "undo")
    ok(bank, "undo")
    assert limit(bank, 1) == {"before": None}
    assert ok(bank, "next_day") == {"day": 2, "failed": []}


def test_refused_batch_takes_back_day_and_spending(bank):
    limit(bank, 100)
    take = {"do": "withdraw", "account": "ann", "amount": 100}
    reply = ask(bank, "batch", commands=[take, {"do": "next_day"}, take, take])
    assert reply == {**OVER, "at": 3}
    assert withdraw(bank, 100)["ok"]
    assert ok(bank, "next_day") == {"day": 2, "failed": []}
