import pytest

from helpers import pay, refused

OK = {"ok": True}


@pytest.fixture
def send(ask):
    """Ann holds 1000, Bob nothing."""
    ask("open", account="ann")
    ask("open", account="bob")
    ask("deposit", account="ann", amount=1000)
    return ask


def plan(send, amount=100, day=2, source="ann", target="bob"):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return send("schedule", **fields)


def planned(number, amount=100, day=2, source="ann", target="bob"):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return {"payment": number, **fields}


def numbers(send):
    return [each["payment"] for each in send("payments")["payments"]]


def next_day(day, *failed):
    listed = [{"payment": number, "error": code} for number, code in failed]
    return {"ok": True, "day": day, "failed": listed}


def balance(send, account):
    return send("balance", account=account)["balance"]


def test_numbers_and_lists_highest_first(send):
    assert plan(send) == {"ok": True, "payment": 1}
    assert plan(send, 5, 7, " bob ", "ann") == {"ok": True, "payment": 2}
    second = planned(2, 5, 7, "bob", "ann")
    assert send("payments") == {"ok": True, "payments": [second, planned(1)]}
    assert send("payments", first=1) == {"ok": True, "payments": [second]}
    assert balance(send, "ann") == 1000


@pytest.mark.parametrize("day", [1, 0, -3, 2.0, True, "2", None])
def test_bad_day(send, day):
    assert plan(send, day=day) == refused("bad_day")
    assert numbers(send) == []
    assert plan(send) == {"ok": True, "payment": 1}


def test_day_must_be_later_than_the_present_one(send):
    send("next_day")
    assert plan(send, day=2) == refused("bad_day")
    assert plan(send, day=3)["ok"]


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"source": "", "amount": 0, "day": 1}, "bad_name"),
        ({"amount": 0, "day": 1}, "bad_amount"),
        ({"amount": 0, "day": "x"}, "bad_amount"),
        ({"target": "ann", "day": 1}, "bad_day"),
        ({"target": "eve", "day": 1}, "bad_day"),
        ({"target": "ann"}, "same_account"),
        ({"target": "eve"}, "unknown_account"),
    ],
)
def test_order_of_errors(send, fields, code):
    assert plan(send, **fields) == refused(code)


def test_closed_account_cannot_be_planned_with(send):
    send("close", account="bob")
    assert plan(send) == refused("closed")


def test_frozen_and_poor_accounts_can_be_planned_with(send):
    send("freeze", account="ann")
    assert plan(send, 5000)["ok"]


def test_cancel(send):
    plan(send)
    assert send("cancel_payment", payment=1) == OK
    assert numbers(send) == []
    assert send("cancel_payment", payment=1) == refused("unknown_payment")
    assert send("next_day") == next_day(2)
    assert balance(send, "bob") == 0
    assert plan(send, day=3) == {"ok": True, "payment": 2}


@pytest.mark.parametrize("number", [2, 0, 1.0, True, "1", None, [1]])
def test_unknown_payment(send, number):
    plan(send)
    assert send("cancel_payment", payment=number) == refused("unknown_payment")
    assert numbers(send) == [1]


def test_runs_on_its_day_only(send):
    plan(send, day=3)
    assert send("next_day") == next_day(2)
    assert balance(send, "bob") == 0
    assert send("next_day") == next_day(3)
    assert balance(send, "bob") == 100
    assert numbers(send) == []
    assert send("cancel_payment", payment=1) == refused("unknown_payment")


def test_is_a_transfer_of_the_new_day_with_fee_and_limit(send):
    send("set_daily_limit", account="ann", amount=100)
    pay(send, 100)
    plan(send)
    send("set_fee", kind="transfer", rate=100)
    assert send("next_day") == next_day(2)
    entries = send("history", account="ann")["entries"][-2:]
    assert [(e["kind"], e["amount"], e["day"]) for e in entries] == [
        ("transfer", -100, 2),
        ("fee", -1, 2),
    ]
    assert pay(send, 1) == refused("over_daily_limit")


def test_refused_ones_are_dropped_and_reported_in_order(send):
    plan(send, 5000)
    plan(send, 600)
    plan(send, 600)
    plan(send, 1, source="bob", target="ann")
    send("freeze", account="bob")
    assert send("next_day") == next_day(
        2, (1, "insufficient"), (3, "insufficient"), (4, "frozen")
    )
    assert numbers(send) == []
    send("unfreeze", account="bob")
    assert send("next_day") == next_day(3)
    assert balance(send, "ann") == 400


def test_earlier_payments_count_for_later_ones(send):
    plan(send, 1, source="bob", target="ann")
    plan(send, 600)
    plan(send, 600)
    plan(send, 1, source="bob", target="ann")
    assert send("next_day") == next_day(2, (1, "insufficient"), (3, "insufficient"))
    assert balance(send, "bob") == 599


@pytest.mark.parametrize("closed", ["bob", "cid"])
def test_close_drops_payments_from_and_to_the_account(send, closed):
    send("open", account="cid")
    plan(send, source="bob", target="cid")
    plan(send, target="ann", source="bob")
    plan(send, target="cid")
    send("close", account=closed)
    assert numbers(send) == ([3] if closed == "bob" else [2])


def test_undo_brings_back_what_was_run_or_dropped(send):
    plan(send)
    send("close", account="bob")
    send("undo")
    send("next_day")
    assert send("undo") == OK
    assert send("payments")["payments"] == [planned(1)]
    assert balance(send, "bob") == 0


def test_in_a_batch_that_is_refused(send):
    plan(send)
    commands = [{"do": "next_day"}, {"do": "cancel_payment", "payment": 1}]
    reply = send("batch", commands=commands)
    assert reply == {**refused("unknown_payment"), "at": 1}
    assert numbers(send) == [1]
    assert balance(send, "bob") == 0
