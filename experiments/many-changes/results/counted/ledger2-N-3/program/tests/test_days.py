import pytest

from test_accounts import ask, refused, transfer
from test_history import entry, history

from bank import Bank


def next_day(bank):
    return bank.answer({"do": "next_day"})


def daily(bank, amount, account="ann"):
    return ask(bank, "set_daily_limit", account, amount=amount)


def over():
    return refused("over_daily_limit")


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=1000)
    return bank


def test_next_day_counts_from_day_one(bank):
    assert next_day(bank) == {"ok": True, "day": 2, "failed": []}
    assert next_day(bank) == {"ok": True, "day": 3, "failed": []}


def test_history_says_the_day(bank):
    next_day(bank)
    ask(bank, "withdraw", amount=1)
    assert history(bank)["entries"] == [
        entry(1, "deposit", 1000, 1000, day=1),
        entry(2, "withdraw", -1, 999, day=2),
    ]


def test_setting_answers_before(bank):
    assert daily(bank, 5) == {"ok": True, "before": None}
    assert daily(bank, None) == {"ok": True, "before": 5}
    assert daily(bank, 0) == {"ok": True, "before": None}


def test_all_ways_out_count_together(bank):
    daily(bank, 60)
    ask(bank, "withdraw", amount=20)
    transfer(bank, amount=20)
    ask(bank, "hold", amount=20)
    ask(bank, "hold", amount=1)
    assert ask(bank, "capture", hold=1)["ok"]
    assert ask(bank, "capture", hold=2) == over()
    assert ask(bank, "withdraw", amount=1) == over()
    assert transfer(bank) == over()
    assert ask(bank, "available")["available"] == 939


def test_next_day_starts_anew(bank):
    daily(bank, 10)
    ask(bank, "withdraw", amount=10)
    next_day(bank)
    assert ask(bank, "withdraw", amount=10)["ok"]


def test_money_that_left_before_the_limit_counts(bank):
    ask(bank, "withdraw", amount=10)
    daily(bank, 15)
    assert ask(bank, "withdraw", amount=6) == over()
    assert ask(bank, "withdraw", amount=5)["ok"]


def test_money_coming_in_does_not_make_room(bank):
    daily(bank, 10)
    ask(bank, "withdraw", amount=10)
    ask(bank, "deposit", amount=10)
    assert ask(bank, "withdraw", amount=1) == over()


def test_fees_do_not_count(bank):
    bank.answer({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    daily(bank, 200)
    assert ask(bank, "withdraw", amount=100)["ok"]
    assert ask(bank, "withdraw", amount=100)["ok"]
    assert ask(bank, "withdraw", amount=1) == over()


def test_no_limit_again(bank):
    daily(bank, 0)
    daily(bank, None)
    assert ask(bank, "withdraw", amount=1000)["ok"]


def test_order_of_errors(bank):
    daily(bank, 5)
    assert ask(bank, "withdraw", amount=2000) == over()
    ask(bank, "freeze")
    assert ask(bank, "withdraw", amount=2000) == refused("frozen")


@pytest.mark.parametrize("amount", [-1, 1.5, True, "1"])
def test_bad_amount(bank, amount):
    assert daily(bank, amount, "eve") == refused("bad_amount")


def test_refused_accounts(bank):
    assert daily(bank, 1, "eve") == refused("unknown_account")
    assert daily(bank, None, "bank") == refused("reserved")
    ask(bank, "close", "bob")
    assert daily(bank, 1, "bob") == refused("closed")


def test_batch_is_refused_as_a_whole(bank):
    daily(bank, 10)
    withdraw = {"do": "withdraw", "account": "ann", "amount": 6}
    commands = [{"do": "next_day"}, withdraw, withdraw]
    answer = bank.answer({"do": "batch", "commands": commands})
    assert answer == {**over(), "at": 2}
    assert next_day(bank)["day"] == 2


def test_undo_takes_back_day_and_limit(bank):
    daily(bank, 0)
    next_day(bank)
    assert bank.answer({"do": "audit"})["commands"][-2:] == [
        "set_daily_limit",
        "next_day",
    ]
    bank.answer({"do": "undo"})
    assert next_day(bank)["day"] == 2
    bank.answer({"do": "undo"})
    bank.answer({"do": "undo"})
    assert ask(bank, "withdraw", amount=1)["ok"]
