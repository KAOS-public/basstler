import pytest

from test_accounts import OK, command, refused
from test_days import after_start
from test_fees import set_fee
from test_transfers import transfer

NEXT = {"do": "next_day"}
UNDO = {"do": "undo"}
LIST = {"do": "payments"}


def schedule(amount=100, day=2, source="ann", target="bob"):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return {"do": "schedule", **fields}


def cancel(payment=1):
    return {"do": "cancel_payment", "payment": payment}


def planned(number, amount=100, day=2, source="ann", target="bob"):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return {"payment": number, **fields}


def new_day(day, *failed):
    listed = [{"payment": number, "error": error} for number, error in failed]
    return {**OK, "day": day, "failed": listed}


def test_payments_are_numbered_and_listed_highest_first():
    answers = after_start(schedule(), schedule(5, 3), LIST, {**LIST, "first": 1})
    assert answers[:2] == [{**OK, "payment": 1}, {**OK, "payment": 2}]
    assert answers[2] == {**OK, "payments": [planned(2, 5, 3), planned(1)]}
    assert answers[3] == {**OK, "payments": [planned(2, 5, 3)]}


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, "2", True, None])
def test_day_must_be_later_than_today(day):
    assert after_start(schedule(day=day)) == [refused("bad_day")]


@pytest.mark.parametrize(
    "sent, error",
    [
        (schedule(0, 1, "eve"), "bad_amount"),
        (schedule(day=1, source="eve"), "bad_day"),
        (schedule(target="eve"), "unknown_account"),
        (schedule(target="ann"), "same_account"),
    ],
)
def test_error_order_of_schedule(sent, error):
    assert after_start(sent) == [refused(error)]


def test_closed_account_cannot_be_planned_with():
    answers = after_start(command("close", "bob"), schedule())
    assert answers[-1] == refused("closed")


def test_money_and_frozen_state_do_not_matter_when_planning():
    answers = after_start(command("freeze"), schedule(10**30))
    assert answers[-1] == {**OK, "payment": 1}


def test_payment_runs_on_its_day_as_a_transfer_with_fee():
    fee = set_fee("transfer", 100)
    history = command("history")
    answers = after_start(schedule(day=3), fee, NEXT, NEXT, history, LIST)
    assert answers[2:4] == [new_day(2), new_day(3)]
    entries = answers[4]["entries"][1:]
    assert [(e["kind"], e["amount"], e["day"]) for e in entries] == [
        ("transfer", -100, 3),
        ("fee", -1, 3),
    ]
    assert answers[5] == {**OK, "payments": []}


def test_refused_payments_are_dropped_and_listed_in_order_tried():
    daily = command("set_daily_limit", amount=500)
    answers = after_start(
        daily,
        schedule(2000, source="bob", target="ann"),
        schedule(400),
        schedule(101),
        schedule(100),
        NEXT,
        LIST,
        command("balance"),
    )
    assert answers[-3] == new_day(2, (1, "insufficient"), (3, "over_daily_limit"))
    assert answers[-2] == {**OK, "payments": []}
    assert answers[-1] == {**OK, "balance": 500}


def test_frozen_payment_is_not_tried_again():
    answers = after_start(
        schedule(), command("freeze"), NEXT, command("unfreeze"), NEXT
    )
    assert answers[2] == new_day(2, (1, "frozen"))
    assert answers[4] == new_day(3)


@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None])
def test_cancel_unknown_payment(number):
    assert after_start(schedule(), cancel(number))[-1] == refused("unknown_payment")


def test_cancelled_or_run_payment_is_unknown():
    answers = after_start(schedule(), cancel(), cancel(), schedule(), NEXT, cancel(2))
    assert answers[1:4] == [OK, refused("unknown_payment"), {**OK, "payment": 2}]
    assert answers[-1] == refused("unknown_payment")


@pytest.mark.parametrize("closed", ["bob", "carl"])
def test_close_ends_payments_on_either_side(closed):
    source = {"bob": "ann", "carl": "carl"}[closed]
    answers = after_start(
        command("open", "carl"),
        schedule(source=source),
        command("close", closed),
        cancel(),
        NEXT,
        UNDO,
        UNDO,
        LIST,
    )
    assert answers[3:5] == [refused("unknown_payment"), new_day(2)]
    assert answers[-1] == {**OK, "payments": [planned(1, source=source)]}


def test_undo_takes_back_next_day_with_its_payments():
    audit = {"do": "audit"}
    balance = command("balance")
    answers = after_start(schedule(), NEXT, audit, UNDO, balance, LIST, NEXT)
    assert answers[2]["commands"][-2:] == ["schedule", "next_day"]
    assert answers[4] == {**OK, "balance": 1000}
    assert answers[5] == {**OK, "payments": [planned(1)]}
    assert answers[6] == new_day(2)


def test_undo_of_schedule_and_cancel():
    answers = after_start(schedule(), cancel(), UNDO, LIST, UNDO, schedule())
    assert answers[3] == {**OK, "payments": [planned(1)]}
    assert answers[-1] == {**OK, "payment": 1}


def test_payments_in_a_batch():
    steps = [schedule(5000), NEXT, transfer(amount=1)]
    answers = after_start({"do": "batch", "commands": steps})
    assert answers[0]["results"][1] == new_day(2, (1, "insufficient"))
    refused_batch = {"do": "batch", "commands": [NEXT, cancel()]}
    answers = after_start(schedule(), refused_batch, LIST)
    assert answers[1] == {**refused("unknown_payment"), "at": 1}
    assert answers[2] == {**OK, "payments": [planned(1)]}


def test_payment_reaches_a_frozen_account():
    freeze = command("freeze", "bob")
    answers = after_start(schedule(), freeze, NEXT, command("balance", "bob"))
    assert answers[-2:] == [new_day(2), {**OK, "balance": 100}]
