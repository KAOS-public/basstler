import pytest

from commands import answer
from helpers import ask, ok


def plan(amount=100, day=2, source="ann", target="bob"):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def schedule(bank, *args, **kwargs):
    return answer(bank, plan(*args, **kwargs))


def refused(code):
    return {"ok": False, "error": code}


def balance(bank, account):
    return ok(bank, "balance", account=account)["balance"]


def pending(bank, **fields):
    return [entry["payment"] for entry in ok(bank, "payments", **fields)["payments"]]


def test_payments_are_numbered_and_listed_highest_first(bank):
    assert schedule(bank, day=3) == {"ok": True, "payment": 1}
    assert schedule(bank, amount=9999) == {"ok": True, "payment": 2}
    first = {"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3}
    assert ok(bank, "payments")["payments"][1] == first
    assert pending(bank) == [2, 1]
    assert pending(bank, first=1) == [2]
    assert ask(bank, "payments", first=0) == refused("bad_amount")
    assert balance(bank, "ann") == 500


@pytest.mark.parametrize("day", [1, 0, -2, 2.0, True, "2", None])
def test_bad_day(bank, day):
    assert schedule(bank, day=day) == refused("bad_day")


def test_order_of_errors(bank):
    assert schedule(bank, amount=0, day=1) == refused("bad_amount")
    assert schedule(bank, day=1, source="eve") == refused("bad_day")
    assert schedule(bank, source="eve", target="eve") == refused("unknown_account")
    assert schedule(bank, target="ann") == refused("same_account")
    ok(bank, "close", account="bob")
    assert schedule(bank) == refused("closed")
    assert schedule(bank, target="bank") == {"ok": True, "payment": 1}


def test_runs_on_its_day_as_a_transfer_with_fee(bank):
    schedule(bank, day=3)
    ok(bank, "set_fee", kind="transfer", rate=1000)
    assert ok(bank, "next_day") == {"day": 2, "failed": []}
    assert balance(bank, "bob") == 0
    assert ok(bank, "next_day") == {"day": 3, "failed": []}
    assert [balance(bank, name) for name in ("ann", "bob", "bank")] == [390, 100, 10]
    entries = ok(bank, "history", account="ann")["entries"][1:]
    assert [(e["kind"], e["day"]) for e in entries] == [("transfer", 3), ("fee", 3)]
    assert pending(bank) == []


def test_refused_payments_are_dropped_and_reported_in_order(bank):
    schedule(bank, amount=600)
    schedule(bank, amount=300)
    schedule(bank, amount=300)
    failed = [
        {"payment": 1, "error": "insufficient"},
        {"payment": 3, "error": "insufficient"},
    ]
    assert ok(bank, "next_day") == {"day": 2, "failed": failed}
    assert balance(bank, "bob") == 300
    assert pending(bank) == []


def test_frozen_and_daily_limit_are_those_of_the_new_day(bank):
    ok(bank, "set_daily_limit", account="ann", amount=100)
    ok(bank, "withdraw", account="ann", amount=100)
    schedule(bank, amount=60)
    schedule(bank, amount=60)
    schedule(bank, amount=1, source="bob", target="ann")
    ok(bank, "freeze", account="bob")
    ok(bank, "unfreeze", account="bob")
    failed = [{"payment": 2, "error": "over_daily_limit"}]
    assert ok(bank, "next_day")["failed"] == failed
    schedule(bank, day=3)
    ok(bank, "freeze", account="ann")
    assert ok(bank, "next_day")["failed"] == [{"payment": 4, "error": "frozen"}]


def test_payment_reaches_a_frozen_account(bank):
    schedule(bank, amount=60)
    ok(bank, "freeze", account="bob")
    assert ok(bank, "next_day")["failed"] == []
    assert balance(bank, "bob") == 60


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, []])
def test_unknown_payment(bank, number):
    schedule(bank)
    assert ask(bank, "cancel_payment", payment=number) == refused("unknown_payment")
    assert pending(bank) == [1]


def test_cancelled_or_past_payments_are_unknown(bank):
    schedule(bank)
    schedule(bank)
    assert ok(bank, "cancel_payment", payment=1) == {}
    assert ask(bank, "cancel_payment", payment=1) == refused("unknown_payment")
    ok(bank, "next_day")
    assert ask(bank, "cancel_payment", payment=2) == refused("unknown_payment")
    assert balance(bank, "bob") == 100


@pytest.mark.parametrize("source, target", [("bob", "ann"), ("ann", "bob")])
def test_closing_either_side_ends_the_payment(bank, source, target):
    schedule(bank, source=source, target=target)
    ok(bank, "close", account="bob")
    assert pending(bank) == []
    assert ok(bank, "next_day") == {"day": 2, "failed": []}


def test_undo(bank):
    schedule(bank)
    ok(bank, "next_day")
    ok(bank, "undo")
    assert pending(bank) == [1]
    assert balance(bank, "bob") == 0
    ok(bank, "cancel_payment", payment=1)
    ok(bank, "undo")
    assert pending(bank) == [1]
    ok(bank, "undo")
    assert schedule(bank) == {"ok": True, "payment": 1}


def test_batch_keeps_failures_and_takes_all_back_when_refused(bank):
    commands = [plan(amount=600), plan(), {"do": "next_day"}]
    broken = [*commands, {"do": "open", "account": "ann"}]
    assert ask(bank, "batch", commands=broken) == {**refused("exists"), "at": 3}
    assert pending(bank) == []
    results = ok(bank, "batch", commands=commands)["results"]
    assert results[2]["failed"] == [{"payment": 1, "error": "insufficient"}]
    assert balance(bank, "bob") == 100
    assert ok(bank, "audit")["commands"][-1] == "batch"
