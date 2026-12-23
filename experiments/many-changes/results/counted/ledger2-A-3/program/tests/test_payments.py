import pytest

# `run` is a fixture: `ann` holds 1000 cents, `bob` nothing.
from test_days import next_day
from test_fees import balance, changes, ok, refused, run, set_fee


def schedule(run, amount=100, day=2, source="ann", target="bob"):
    return run("schedule", amount=amount, day=day, to=target, **{"from": source})


def cancel(run, number=1):
    return run("cancel_payment", payment=number)


def payments(run, **fields):
    return run("payments", **fields)


def item(number, amount=100, day=2, source="ann", target="bob"):
    fields = {"payment": number, "amount": amount, "day": day}
    return {**fields, "from": source, "to": target}


def failure(number, code):
    return {"payment": number, "error": code}


def test_payments_are_numbered_and_listed_highest_first(run):
    assert schedule(run) == ok(payment=1)
    assert schedule(run, 5, 7, "bob", "ann") == ok(payment=2)
    second = item(2, 5, 7, "bob", "ann")
    assert payments(run) == ok(payments=[second, item(1)])
    assert payments(run, first=1) == ok(payments=[second])
    assert balance(run, "ann") == 1000


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, True, "2", None])
def test_bad_day(run, day):
    assert schedule(run, day=day) == refused("bad_day")


def test_today_moves_on(run):
    next_day(run)
    assert schedule(run, day=2) == refused("bad_day")
    assert schedule(run, day=3) == ok(payment=1)


def test_order_of_the_errors(run):
    assert schedule(run, amount=0, day=1) == refused("bad_amount")
    assert schedule(run, day=1, source="eve") == refused("bad_day")
    assert schedule(run, source="eve", target="eve") == refused("unknown_account")
    assert schedule(run, target="ann") == refused("same_account")
    run("close", account="bob")
    assert schedule(run) == refused("closed")


def test_neither_money_nor_freezing_matters_when_planning(run):
    run("freeze", account="bob")
    assert schedule(run, amount=5000) == ok(payment=1)


def test_reaches_a_frozen_account(run):
    schedule(run)
    run("freeze", account="bob")
    assert next_day(run) == ok(day=2, failed=[])
    assert balance(run, "bob") == 100


def test_runs_on_its_day_like_a_transfer(run):
    set_fee(run, 1000, "transfer")
    schedule(run, day=3)
    assert next_day(run) == ok(day=2, failed=[])
    assert balance(run, "bob") == 0
    assert next_day(run) == ok(day=3, failed=[])
    assert balance(run, "ann") == 890
    assert changes(run, "bob") == [(3, "transfer", 100, 100)]
    assert [entry[1] for entry in changes(run, "ann")] == ["deposit", "transfer", "fee"]
    assert payments(run) == ok(payments=[])
    assert run("audit")["commands"][-2:] == ["next_day", "next_day"]


def test_runs_in_the_order_of_the_numbers_and_drops_the_refused(run):
    schedule(run, 50, source="bob", target="ann")  # before bob has money
    schedule(run, 600)
    schedule(run, 600)
    schedule(run, 50, source="bob", target="ann")
    failed = [failure(1, "insufficient"), failure(3, "insufficient")]
    assert next_day(run) == ok(day=2, failed=failed)
    assert balance(run, "bob") == 550
    assert payments(run) == ok(payments=[])
    assert next_day(run) == ok(day=3, failed=[])


def test_frozen_and_daily_limit(run):
    run("set_daily_limit", account="ann", amount=100)
    run("withdraw", account="ann", amount=100)  # does not count on the next day
    schedule(run)
    schedule(run, 1)
    schedule(run, source="bank", target="ann")
    run("freeze", account="bank")
    failed = [failure(2, "over_daily_limit"), failure(3, "frozen")]
    assert next_day(run) == ok(day=2, failed=failed)
    assert run("withdraw", account="ann", amount=1) == refused("over_daily_limit")


def test_cancel(run):
    schedule(run)
    assert cancel(run) == ok()
    assert cancel(run) == refused("unknown_payment")
    assert next_day(run) == ok(day=2, failed=[])
    assert balance(run, "bob") == 0


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", [], None])
def test_unknown_payment(run, number):
    schedule(run)
    assert cancel(run, number) == refused("unknown_payment")


def test_cannot_cancel_once_the_day_has_come(run):
    schedule(run)
    next_day(run)
    assert cancel(run) == refused("unknown_payment")


@pytest.mark.parametrize("source, target", [("bob", "ann"), ("ann", "bob")])
def test_closing_an_account_drops_its_payments(run, source, target):
    schedule(run, source=source, target=target)
    schedule(run, target="bank")
    assert run("close", account="bob") == ok()
    assert payments(run) == ok(payments=[item(2, target="bank")])
    assert cancel(run) == refused("unknown_payment")
    assert next_day(run) == ok(day=2, failed=[])


def test_in_a_batch_and_undone(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}
    reply = run("batch", commands=[plan, {"do": "next_day"}])
    assert reply == ok(results=[ok(payment=1), ok(day=2, failed=[])])
    assert balance(run, "bob") == 100
    run("undo")
    assert balance(run, "bob") == 0
    assert payments(run) == ok(payments=[])
