import pytest

from test_accounts import ask, balance_of, refused, transfer
from test_days import daily, next_day
from test_history import entry, history

from bank import Bank


def schedule(bank, amount=100, day=2, source="ann", target="bob"):
    command = {"do": "schedule", "from": source, "to": target}
    return bank.answer({**command, "amount": amount, "day": day})


def cancel(bank, number=1):
    return bank.answer({"do": "cancel_payment", "payment": number})


def payments(bank, **fields):
    return bank.answer({"do": "payments", **fields})["payments"]


def numbers(bank):
    return [payment["payment"] for payment in payments(bank)]


def day_answer(day, *failed):
    entries = [{"payment": number, "error": error} for number, error in failed]
    return {"ok": True, "day": day, "failed": entries}


@pytest.fixture
def bank():
    """ann has 500, bob has nothing."""
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=500)
    return bank


def test_payments_are_numbered_and_listed_highest_first(bank):
    assert schedule(bank, day=3) == {"ok": True, "payment": 1}
    assert schedule(bank, 7, 2, "bob", "ann") == {"ok": True, "payment": 2}
    assert payments(bank) == [
        {"payment": 2, "from": "bob", "to": "ann", "amount": 7, "day": 2},
        {"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3},
    ]
    assert payments(bank, first=1) == payments(bank)[:1]


def test_bad_first(bank):
    answer = bank.answer({"do": "payments", "first": 0})
    assert answer == refused("bad_amount")


def test_payment_runs_on_its_day_as_a_transfer(bank):
    bank.answer({"do": "set_fee", "kind": "transfer", "rate": 1000})
    schedule(bank, day=3)
    assert next_day(bank) == day_answer(2)
    assert ask(bank, "balance", "bob") == balance_of(0)
    assert next_day(bank) == day_answer(3)
    assert ask(bank, "balance", "bob") == balance_of(100)
    assert ask(bank, "balance", "bank") == balance_of(10)
    assert history(bank)["entries"][1:] == [
        entry(2, "transfer", -100, 400, day=3),
        entry(4, "fee", -10, 390, day=3),
    ]
    assert payments(bank) == []


def test_payments_run_by_number_and_refused_ones_are_dropped(bank):
    schedule(bank, 600)
    schedule(bank, 50, source="bob", target="ann")
    schedule(bank, 500)
    schedule(bank, 50, source="bob", target="ann")
    answer = next_day(bank)
    assert answer == day_answer(2, (1, "insufficient"), (2, "insufficient"))
    assert ask(bank, "balance") == balance_of(50)
    assert payments(bank) == []


def test_frozen_and_daily_limit_are_checked_on_the_day(bank):
    ask(bank, "freeze")
    assert schedule(bank)["ok"]
    assert next_day(bank) == day_answer(2, (1, "frozen"))
    ask(bank, "unfreeze")
    daily(bank, 150)
    ask(bank, "withdraw", amount=100)
    schedule(bank, 100, 3)
    schedule(bank, 100, 3)
    assert next_day(bank) == day_answer(3, (3, "over_daily_limit"))
    assert ask(bank, "withdraw", amount=51) == refused("over_daily_limit")


@pytest.mark.parametrize("day", [0, 1, -3, True, 2.0, "2", None])
def test_bad_day(bank, day):
    assert schedule(bank, day=day, source="eve") == refused("bad_day")
    assert schedule(bank, amount=0, day=day) == refused("bad_amount")


def test_refused_accounts_take_no_number(bank):
    assert schedule(bank, source="eve") == refused("unknown_account")
    assert schedule(bank, target="eve") == refused("unknown_account")
    assert schedule(bank, target="ann") == refused("same_account")
    ask(bank, "close", "bob")
    assert schedule(bank) == refused("closed")
    assert schedule(bank, target="bank") == {"ok": True, "payment": 1}


def test_cancel(bank):
    schedule(bank)
    assert cancel(bank) == {"ok": True}
    assert cancel(bank) == refused("unknown_payment")
    assert next_day(bank) == day_answer(2)
    assert ask(bank, "balance", "bob") == balance_of(0)


@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", None, [1]])
def test_no_such_payment(bank, number):
    schedule(bank)
    assert cancel(bank, number) == refused("unknown_payment")
    assert numbers(bank) == [1]


def test_payment_whose_day_has_come_is_unknown(bank):
    schedule(bank)
    next_day(bank)
    assert cancel(bank) == refused("unknown_payment")


@pytest.mark.parametrize("closed", ["bob", "cid"])
def test_closing_either_side_ends_the_payment(bank, closed):
    ask(bank, "open", "cid")
    schedule(bank, source="cid", target="bob")
    schedule(bank, target="bank")
    ask(bank, "close", closed)
    assert numbers(bank) == [2]
    assert cancel(bank) == refused("unknown_payment")
    assert next_day(bank) == day_answer(2)


def test_refused_close_keeps_the_payment(bank):
    schedule(bank)
    assert ask(bank, "close") == refused("not_empty")
    assert numbers(bank) == [1]


def test_audit_and_undo(bank):
    schedule(bank)
    next_day(bank)
    commands = bank.answer({"do": "audit"})["commands"]
    assert commands[-2:] == ["schedule", "next_day"]
    bank.answer({"do": "undo"})
    assert numbers(bank) == [1]
    assert ask(bank, "balance", "bob") == balance_of(0)
    bank.answer({"do": "undo"})
    assert schedule(bank) == {"ok": True, "payment": 1}


def test_refused_batch_keeps_the_payments(bank):
    schedule(bank)
    commands = [{"do": "next_day"}, {"do": "cancel_payment", "payment": 1}]
    answer = bank.answer({"do": "batch", "commands": commands})
    assert answer == {**refused("unknown_payment"), "at": 1}
    assert numbers(bank) == [1]
    assert transfer(bank, amount=500)["ok"]
