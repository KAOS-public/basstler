import pytest

from test_batch import ANN, OK, batch, deposit, new_bank, refused
from commands import execute

NEXT = {"do": "next_day"}
BOB = {"do": "open", "account": "bob"}


def limit(amount, name="ann"):
    return {"do": "set_daily_limit", "account": name, "amount": amount}


def withdraw(amount):
    return {"do": "withdraw", "account": "ann", "amount": amount}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def hold(amount):
    return {"do": "hold", "account": "ann", "amount": amount}


CAPTURE = {"do": "capture", "hold": 1}
OVER = refused("over_daily_limit")


@pytest.fixture
def bank():
    return new_bank(ANN, BOB, deposit(1000))


def test_next_day_counts_from_one(bank):
    assert execute(bank, NEXT) == {"ok": True, "day": 2, "failed": []}
    assert execute(bank, NEXT) == {"ok": True, "day": 3, "failed": []}


def test_entries_carry_their_day(bank):
    execute(bank, NEXT)
    execute(bank, withdraw(1))
    history = execute(bank, {"do": "history", "account": "ann"})
    assert [entry["day"] for entry in history["entries"]] == [1, 2]


def test_set_answers_the_limit_before(bank):
    assert execute(bank, limit(5)) == {"ok": True, "before": None}
    assert execute(bank, limit(None)) == {"ok": True, "before": 5}
    assert execute(bank, limit(0)) == {"ok": True, "before": None}
    assert execute(bank, withdraw(1)) == OVER


@pytest.mark.parametrize("value", [-1, True, "5", 1.0, []])
def test_bad_amount(bank, value):
    assert execute(bank, limit(value)) == refused("bad_amount")
    assert execute(bank, limit(value, "nobody")) == refused("bad_amount")


def test_refusals(bank):
    assert execute(bank, limit(1, "nobody")) == refused("unknown_account")
    assert execute(bank, limit(1, "bank")) == refused("reserved")
    assert execute(bank, {"do": "close", "account": "bob"}) == OK
    assert execute(bank, limit(1, "bob")) == refused("closed")


def test_all_money_leaving_counts_until_the_next_day(bank):
    for request in (withdraw(10), transfer(20), hold(30), CAPTURE):
        assert execute(bank, request)["ok"]
    assert execute(bank, limit(70))["ok"]  # set after the money left
    assert execute(bank, deposit(500))["ok"]
    assert execute(bank, withdraw(11)) == OVER
    assert execute(bank, transfer(11)) == OVER
    assert execute(bank, withdraw(10))["ok"]
    execute(bank, NEXT)
    assert execute(bank, withdraw(70))["ok"]
    assert execute(bank, withdraw(1)) == OVER


def test_fees_do_not_count(bank):
    execute(bank, {"do": "set_fee", "kind": "withdraw", "rate": 1000})
    execute(bank, limit(100))
    assert execute(bank, withdraw(50))["ok"]
    assert execute(bank, withdraw(50)) == {
        "ok": True, "balance": 890, "left": 890}


def test_comes_after_frozen_and_before_insufficient(bank):
    execute(bank, limit(5))
    assert execute(bank, withdraw(5000)) == OVER
    assert execute(bank, transfer(5000)) == OVER
    execute(bank, {"do": "freeze", "account": "ann"})
    assert execute(bank, withdraw(6)) == refused("frozen")


def test_hold_is_free_but_capture_is_limited(bank):
    execute(bank, limit(5))
    assert execute(bank, hold(6))["ok"]
    assert execute(bank, CAPTURE) == OVER
    assert execute(bank, {"do": "holds", "account": "ann"})["holds"]
    execute(bank, limit(6))
    assert execute(bank, CAPTURE)["ok"]


def test_undo_and_refused_batch_restore_day_and_sum(bank):
    execute(bank, limit(10))
    execute(bank, withdraw(10))
    assert execute(bank, batch(NEXT, withdraw(10), withdraw(1))) == refused(
        "over_daily_limit", at=2)
    assert execute(bank, withdraw(1)) == OVER
    execute(bank, NEXT)
    execute(bank, {"do": "undo"})
    assert execute(bank, withdraw(1)) == OVER
    assert execute(bank, NEXT) == {"ok": True, "day": 2, "failed": []}
