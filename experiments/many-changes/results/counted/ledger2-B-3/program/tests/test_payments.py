import pytest

from commands import execute
from test_batch import ANN, OK, batch, deposit, new_bank, refused

NEXT = {"do": "next_day"}
UNDO = {"do": "undo"}
BOB = {"do": "open", "account": "bob"}
LIST = {"do": "payments"}


def schedule(amount=10, day=2, source="ann", target="bob"):
    return {"do": "schedule", "from": source, "to": target,
            "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


def listed(number, amount=10, day=2, source="ann", target="bob"):
    return {"payment": number, "from": source, "to": target,
            "amount": amount, "day": day}


def next_day(day, *failed):
    return {"ok": True, "day": day, "failed": [
        {"payment": number, "error": error} for number, error in failed]}


@pytest.fixture
def bank():
    return new_bank(ANN, BOB, deposit(100))


def balance(bank, name="ann"):
    return execute(bank, {"do": "balance", "account": name})["balance"]


def test_numbered_and_listed_highest_first(bank):
    assert execute(bank, schedule(day=5)) == {"ok": True, "payment": 1}
    assert execute(bank, schedule(day=2)) == {"ok": True, "payment": 2}
    both = [listed(2), listed(1, day=5)]
    assert execute(bank, LIST) == {"ok": True, "payments": both}
    assert execute(bank, {**LIST, "first": 1})["payments"] == both[:1]
    assert execute(bank, {**LIST, "first": 0}) == refused("bad_amount")


@pytest.mark.parametrize("day", [1, 0, -1, True, "3", 3.0, None])
def test_bad_day(bank, day):
    assert execute(bank, schedule(day=day, source="zed")) == refused("bad_day")
    assert execute(bank, schedule(0, day=day)) == refused("bad_amount")


def test_refusals_use_no_number(bank):
    execute(bank, {"do": "open", "account": "cy"})
    execute(bank, {"do": "close", "account": "cy"})
    for request, error in (
            (schedule(source="zed"), "unknown_account"),
            (schedule(target=" bob "), "unknown_account"),
            (schedule(target="ann"), "same_account"),
            (schedule(source="cy"), "closed"),
            (schedule(target="cy"), "closed")):
        assert execute(bank, request) == refused(error)
    assert execute(bank, schedule())["payment"] == 1


def test_frozen_and_money_do_not_matter_yet(bank):
    execute(bank, {"do": "freeze", "account": "ann"})
    assert execute(bank, schedule(5000))["ok"]


def test_cancel(bank):
    execute(bank, schedule())
    assert execute(bank, cancel(1)) == OK
    assert execute(bank, cancel(1)) == refused("unknown_payment")
    assert execute(bank, NEXT) == next_day(2)
    assert balance(bank) == 100


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_unknown_payment(bank, number):
    execute(bank, schedule())
    assert execute(bank, cancel(number)) == refused("unknown_payment")


def test_runs_on_its_day_as_a_transfer(bank):
    execute(bank, {"do": "set_fee", "kind": "transfer", "rate": 1000})
    execute(bank, schedule(day=3))
    assert execute(bank, NEXT) == next_day(2)
    assert balance(bank) == 100
    assert execute(bank, NEXT) == next_day(3)
    assert (balance(bank), balance(bank, "bob")) == (89, 10)
    entries = execute(bank, {"do": "history", "account": "ann"})["entries"]
    assert [(e["kind"], e["day"]) for e in entries[1:]] == [
        ("transfer", 3), ("fee", 3)]
    assert execute(bank, LIST)["payments"] == []
    assert execute(bank, cancel(1)) == refused("unknown_payment")
    assert execute(bank, {"do": "audit"})["commands"][-2:] == [
        "next_day", "next_day"]


def test_refused_ones_are_dropped_and_listed_in_order(bank):
    execute(bank, schedule(500))
    execute(bank, schedule(60))
    execute(bank, schedule(60))
    assert execute(bank, NEXT) == next_day(
        2, (1, "insufficient"), (3, "insufficient"))
    assert balance(bank) == 40
    assert execute(bank, LIST)["payments"] == []


def test_frozen_and_daily_limit_on_the_new_day(bank):
    execute(bank, {"do": "set_daily_limit", "account": "ann", "amount": 15})
    execute(bank, {"do": "withdraw", "account": "ann", "amount": 15})
    execute(bank, schedule())  # fits, as a new day starts at 0
    execute(bank, schedule())
    execute(bank, schedule(source="bank"))
    execute(bank, {"do": "freeze", "account": "bank"})
    assert execute(bank, NEXT) == next_day(
        2, (2, "over_daily_limit"), (3, "frozen"))


def test_close_ends_payments_and_undo_brings_them_back(bank):
    execute(bank, schedule(source="bob", target="ann"))
    execute(bank, schedule(source="bank"))
    execute(bank, schedule(target="bank"))
    execute(bank, {"do": "close", "account": "bob"})
    assert execute(bank, LIST)["payments"] == [listed(3, target="bank")]
    assert execute(bank, cancel(1)) == refused("unknown_payment")
    execute(bank, UNDO)
    assert len(execute(bank, LIST)["payments"]) == 3


def test_undo_and_refused_batch_take_payments_back(bank):
    execute(bank, schedule())
    assert execute(bank, batch(schedule(), NEXT, cancel(1))) == refused(
        "unknown_payment", at=2)
    assert execute(bank, LIST)["payments"] == [listed(1)]
    assert balance(bank) == 100
    execute(bank, NEXT)
    execute(bank, UNDO)
    assert execute(bank, LIST)["payments"] == [listed(1)]
    assert balance(bank) == 100
    assert execute(bank, schedule())["payment"] == 2


def test_refused_payment_does_not_refuse_the_batch(bank):
    answer = execute(bank, batch(schedule(500), NEXT))
    assert answer["results"][1] == next_day(2, (1, "insufficient"))
