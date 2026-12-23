import pytest

from tests.answers import ok, refused


@pytest.fixture
def funded(send):
    """ann has 1000, bob and cid have nothing."""
    for name in ("ann", "bob", "cid"):
        send("open", account=name)
    send("deposit", account="ann", amount=1000)
    return send


def schedule(send, source="ann", target="bob", amount=100, day=3):
    return send("schedule", **{"from": source, "to": target, "amount": amount, "day": day})


def row(payment, source="ann", target="bob", amount=100, day=3):
    return {"payment": payment, "from": source, "to": target, "amount": amount, "day": day}


def balance(send, account):
    return send("balance", account=account)["balance"]


def failure(payment, error):
    return {"payment": payment, "error": error}


def test_numbers_and_list_highest_first(funded):
    assert schedule(funded) == ok(payment=1)
    assert schedule(funded, day=2) == ok(payment=2)
    assert funded("payments") == ok(payments=[row(2, day=2), row(1)])
    assert funded("payments", first=1) == ok(payments=[row(2, day=2)])
    assert funded("payments", first=0) == refused("bad_amount")


def test_runs_on_its_day_only(funded):
    schedule(funded)
    assert funded("next_day") == ok(day=2, failed=[])
    assert balance(funded, "bob") == 0
    assert funded("next_day") == ok(day=3, failed=[])
    assert balance(funded, "bob") == 100
    assert funded("payments") == ok(payments=[])
    assert funded("cancel_payment", payment=1) == refused("unknown_payment")
    entry = funded("history", account="bob")["entries"][0]
    assert (entry["kind"], entry["day"]) == ("transfer", 3)


@pytest.mark.parametrize("day", [1, 0, -1, True, 2.0, "2", None, [2]])
def test_bad_day(funded, day):
    assert schedule(funded, source="eve", day=day) == refused("bad_day")
    assert funded("payments") == ok(payments=[])


def test_order_of_refusals(funded):
    assert schedule(funded, amount=0, day=1) == refused("bad_amount")
    assert schedule(funded, source="eve") == refused("unknown_account")
    assert schedule(funded, target=" bob") == refused("unknown_account")
    assert schedule(funded, target="ann") == refused("same_account")
    funded("close", account="cid")
    assert schedule(funded, target="cid") == refused("closed")
    assert schedule(funded) == ok(payment=1)


def test_money_and_freezing_do_not_matter_when_planning(funded):
    funded("freeze", account="ann")
    funded("set_daily_limit", account="ann", amount=0)
    assert schedule(funded, amount=5000) == ok(payment=1)
    assert funded("available", account="ann") == ok(available=1000)


def test_cancel(funded):
    schedule(funded, day=2)
    assert funded("cancel_payment", payment=1) == ok()
    assert funded("cancel_payment", payment=1) == refused("unknown_payment")
    assert funded("next_day") == ok(day=2, failed=[])
    assert balance(funded, "bob") == 0
    assert schedule(funded, day=3) == ok(payment=2)


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_unknown_payment(funded, number):
    schedule(funded)
    assert funded("cancel_payment", payment=number) == refused("unknown_payment")


def test_tried_in_order_of_numbers_and_refused_ones_are_dropped(funded):
    schedule(funded, source="bob", target="cid", day=2)
    schedule(funded, day=2)
    schedule(funded, source="bob", target="cid", day=2)
    schedule(funded, amount=901, day=2)
    assert funded("next_day") == ok(
        day=2, failed=[failure(1, "insufficient"), failure(4, "insufficient")]
    )
    assert balance(funded, "cid") == 100
    assert funded("payments") == ok(payments=[])


def test_frozen_and_daily_limit_as_for_a_transfer(funded):
    funded("set_daily_limit", account="ann", amount=100)
    funded("transfer", **{"from": "ann", "to": "bob", "amount": 100})
    schedule(funded, day=2)
    schedule(funded, day=2, amount=1)
    schedule(funded, target="cid", day=3)
    assert funded("next_day") == ok(day=2, failed=[failure(2, "over_daily_limit")])
    funded("freeze", account="ann")
    assert funded("next_day") == ok(day=3, failed=[failure(3, "frozen")])


def test_payment_reaches_a_frozen_account(funded):
    funded("set_fee", kind="transfer", rate=1000)
    funded("freeze", account="bob")
    funded("freeze", account="bank")
    schedule(funded, day=2)
    assert funded("next_day") == ok(day=2, failed=[])
    assert balance(funded, "ann") == 890
    assert balance(funded, "bank") == 10


def test_fee_of_the_new_day_is_taken(funded):
    schedule(funded, day=2)
    funded("set_fee", kind="transfer", rate=1000)
    funded("next_day")
    assert balance(funded, "ann") == 890
    assert balance(funded, "bank") == 10


@pytest.mark.parametrize("closed", ["bob", "cid"])
def test_closing_either_side_ends_the_payment(funded, closed):
    funded("set_limit", account="cid", limit=500)
    schedule(funded, source="cid", target="bob", day=2)
    funded("close", account=closed)
    assert funded("payments") == ok(payments=[])
    assert funded("cancel_payment", payment=1) == refused("unknown_payment")
    assert funded("next_day") == ok(day=2, failed=[])
    funded("undo")
    funded("undo")
    assert funded("payments") == ok(payments=[row(1, source="cid", day=2)])


def test_one_command_for_audit_and_undo(funded):
    schedule(funded, day=2)
    before = [funded("accounts"), funded("payments")]
    funded("next_day")
    assert funded("audit")["commands"][-2:] == ["schedule", "next_day"]
    funded("undo")
    assert [funded("accounts"), funded("payments")] == before


def test_refused_batch_keeps_the_payment(funded):
    schedule(funded, day=2)
    commands = [{"do": "next_day"}, {"do": "cancel_payment", "payment": 1}]
    assert funded("batch", commands=commands) == {
        "ok": False, "error": "unknown_payment", "at": 1,
    }
    assert funded("payments") == ok(payments=[row(1, day=2)])
    assert balance(funded, "bob") == 0


def test_refused_payment_does_not_refuse_a_batch(funded):
    schedule(funded, amount=5000, day=2)
    result = funded("batch", commands=[{"do": "next_day"}])
    assert result == ok(results=[ok(day=2, failed=[failure(1, "insufficient")])])
