import pytest
from helpers import OK, balance, entries, refused, transfer


def schedule(run, amount=100, day=2, source="ann", target="bob"):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return run("schedule", **fields)


def cancel(run, number):
    return run("cancel_payment", payment=number)


def payments(run):
    return run("payments")["payments"]


def next_day(run):
    return run("next_day")["failed"]


def failure(number, code):
    return {"payment": number, "error": code}


def test_schedule_numbers_and_lists_highest_first(ann):
    history = ann("history", account="ann")
    assert schedule(ann, day=3, source=" ann ") == {"ok": True, "payment": 1}
    assert schedule(ann, amount=9000) == {"ok": True, "payment": 2}
    first = {"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3}
    second = {**first, "payment": 2, "amount": 9000, "day": 2}
    assert ann("payments") == {"ok": True, "payments": [second, first]}
    assert ann("payments", first=1)["payments"] == [second]
    assert ann("payments", first=0) == refused("bad_amount")
    assert ann("history", account="ann") == history


def test_frozen_accounts_can_be_scheduled(ann):
    ann("freeze", account="ann")
    ann("freeze", account="bob")
    assert schedule(ann)["ok"]


@pytest.mark.parametrize("day", [1, 0, -3, True, 2.0, "2", None])
def test_bad_day(ann, day):
    assert schedule(ann, day=day) == refused("bad_day")
    assert schedule(ann, day=day, source="eve") == refused("bad_day")
    assert schedule(ann)["payment"] == 1


def test_day_must_be_later_than_today(ann):
    next_day(ann)
    assert schedule(ann, day=2) == refused("bad_day")
    assert schedule(ann, day=3)["ok"]


def test_bad_amount_comes_before_bad_day(ann):
    assert schedule(ann, amount=0, day=1) == refused("bad_amount")


@pytest.mark.parametrize(
    "source, target, code",
    [
        (" ", "bob", "bad_name"),
        ("eve", "bob", "unknown_account"),
        ("ann", "eve", "unknown_account"),
        ("ann", "ann", "same_account"),
        ("ann", "cat", "closed"),
        ("cat", "bob", "closed"),
    ],
)
def test_account_errors(ann, source, target, code):
    ann("open", account="cat")
    ann("close", account="cat")
    assert schedule(ann, source=source, target=target) == refused(code)


def test_payment_runs_on_its_day_like_a_transfer(ann):
    ann("set_fee", kind="transfer", rate=1000)
    schedule(ann, day=3)
    assert next_day(ann) == []
    assert balance(ann) == 500
    assert next_day(ann) == []
    assert entries(ann, "ann")[1:] == [
        (2, "transfer", -100, 400),
        (4, "fee", -10, 390),
    ]
    assert entries(ann, "bob") == [(3, "transfer", 100, 100)]
    assert ann("history", account="bob")["entries"][0]["day"] == 3
    assert payments(ann) == []


def test_run_by_rising_number_and_refused_ones_are_dropped(ann):
    schedule(ann, amount=400)
    schedule(ann, amount=200)
    schedule(ann, amount=100)
    schedule(ann, amount=1)
    assert next_day(ann) == [failure(2, "insufficient"), failure(4, "insufficient")]
    assert balance(ann) == 0
    assert payments(ann) == []
    ann("deposit", account="ann", amount=500)
    assert next_day(ann) == []
    assert balance(ann) == 500


def test_refusals_of_the_new_day(ann):
    ann("set_daily_limit", account="ann", amount=100)
    transfer(ann, "ann", "bob", 100)
    schedule(ann, amount=100)
    schedule(ann, amount=1)
    assert next_day(ann) == [failure(2, "over_daily_limit")]
    ann("freeze", account="ann")
    schedule(ann, day=3)
    assert next_day(ann) == [failure(3, "frozen")]


def test_held_money_is_not_paid_out(ann):
    schedule(ann, amount=100)
    ann("hold", account="ann", amount=401)
    assert next_day(ann) == [failure(1, "insufficient")]


@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", None, [1]])
def test_unknown_payment(ann, number):
    schedule(ann)
    assert cancel(ann, number) == refused("unknown_payment")
    assert len(payments(ann)) == 1


def test_cancelled_and_due_payments_are_unknown(ann):
    schedule(ann)
    schedule(ann)
    assert cancel(ann, 1) == OK
    assert cancel(ann, 1) == refused("unknown_payment")
    next_day(ann)
    assert cancel(ann, 2) == refused("unknown_payment")
    assert balance(ann) == 400


@pytest.mark.parametrize("closed", ["bob", "cat"])
def test_closing_either_side_ends_the_payment(ann, closed):
    ann("open", account="cat")
    schedule(ann, source="cat", target="bob")
    ann("close", account=closed)
    assert payments(ann) == []
    assert cancel(ann, 1) == refused("unknown_payment")
    assert next_day(ann) == []


def test_audit_lists_the_commands_given(ann):
    schedule(ann)
    schedule(ann)
    cancel(ann, 2)
    payments(ann)
    next_day(ann)
    commands = ann("audit")["commands"]
    assert commands[-4:] == ["schedule", "schedule", "cancel_payment", "next_day"]


def test_undo_takes_back_the_day_with_its_payments(ann):
    schedule(ann)
    next_day(ann)
    assert ann("undo") == OK
    assert balance(ann) == 500
    assert len(payments(ann)) == 1
    assert ann("undo") == OK
    assert payments(ann) == []
    assert schedule(ann)["payment"] == 1


def test_undo_brings_back_a_cancelled_payment(ann):
    schedule(ann)
    cancel(ann, 1)
    ann("undo")
    assert len(payments(ann)) == 1


def test_batch_runs_and_takes_back_payments(ann):
    planned = {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2}
    bad = {"do": "cancel_payment", "payment": 1}
    reply = ann("batch", commands=[planned, {"do": "next_day"}, bad])
    assert reply == {"ok": False, "error": "unknown_payment", "at": 2}
    assert balance(ann) == 500
    assert payments(ann) == []
    reply = ann("batch", commands=[planned, {"do": "next_day"}])
    assert reply["results"][1] == {"ok": True, "day": 2, "failed": []}
    assert entries(ann, "bob")[0][1] == "transfer"
