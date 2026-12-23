import pytest

from helpers import pay, refused

OK = {"ok": True}


@pytest.fixture
def send(ask_ann):
    """Ann has 500, Bob nothing."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=500)
    return ask_ann


def minimum(send, amount, account="ann", **fields):
    return send("set_minimum", account, amount=amount, **fields)


def available(amount):
    return {"ok": True, "available": amount}


def test_answers_with_the_minimum_valid_until_then(send):
    assert minimum(send, 200) == {"ok": True, "before": 0}
    assert minimum(send, 500) == {"ok": True, "before": 200}
    assert minimum(send, 0) == {"ok": True, "before": 500}


def test_withdraw_and_transfer_leave_the_minimum(send):
    minimum(send, 200)
    assert send("available") == available(300)
    assert send("withdraw", amount=301) == refused("insufficient")
    assert send("withdraw", amount=100) == {"ok": True, "balance": 400, "left": 200}
    assert pay(send, 201) == refused("insufficient")
    assert pay(send, 200) == {"ok": True, "left": 0}


def test_fee_must_not_cut_into_the_minimum(send):
    send("set_fee", kind="withdraw", rate=100)
    minimum(send, 200)
    assert send("withdraw", amount=300) == refused("insufficient")
    assert send("withdraw", amount=297) == {"ok": True, "balance": 200, "left": 0}


def test_holds_and_captures_respect_the_minimum(send):
    minimum(send, 200)
    assert send("hold", amount=301) == refused("insufficient")
    assert send("hold", amount=300) == {"ok": True, "hold": 1}
    assert send("available") == available(0)
    assert send("capture", hold=1) == {"ok": True, "left": 0}
    assert send("balance") == {"ok": True, "balance": 200}


def test_planned_payment_leaves_the_minimum(send):
    send("schedule", **{"from": "ann", "to": "bob", "amount": 400, "day": 2})
    minimum(send, 200)
    assert send("next_day")["failed"] == [{"payment": 1, "error": "insufficient"}]


def test_credit_limit_does_not_count_until_the_minimum_is_0(send):
    send("set_limit", limit=100)
    minimum(send, 1)
    assert send("available") == available(499)
    assert send("set_limit", limit=0) == {"ok": True, "before": 100}
    assert send("set_limit", limit=50) == {"ok": True, "before": 0}
    assert send("withdraw", amount=500) == refused("insufficient")
    minimum(send, 0)
    assert send("available") == available(550)


@pytest.mark.parametrize("amount", [501, 401])
def test_minimum_the_account_does_not_have(send, amount):
    send("set_limit", limit=1000)
    send("hold", amount=100)
    assert minimum(send, amount) == refused("insufficient")
    assert minimum(send, 400) == {"ok": True, "before": 0}


def test_account_on_credit(send):
    send("set_limit", limit=100)
    send("withdraw", amount=550)
    assert minimum(send, 1) == refused("insufficient")
    assert minimum(send, 0) == {"ok": True, "before": 0}


@pytest.mark.parametrize("amount", [-1, 1.5, True, "5", None])
def test_bad_amount(send, amount):
    assert minimum(send, amount) == refused("bad_amount")


@pytest.mark.parametrize(
    "account, amount, code",
    [
        ("bank", 0, "reserved"),
        ("bank", -1, "bad_amount"),
        ("eve", 0, "unknown_account"),
    ],
)
def test_refusals(send, account, amount, code):
    assert minimum(send, amount, account) == refused(code)


def test_only_the_owner_sets_it(send):
    send("set_owner", owner="Ann")
    assert minimum(send, 1) == refused("not_allowed")
    assert minimum(send, 1, by="Ann") == {"ok": True, "before": 0}


def test_frozen_account_accepts_it_and_closed_does_not(send):
    send("freeze")
    assert minimum(send, 1) == {"ok": True, "before": 0}
    send("close", "bob")
    assert minimum(send, 0, "bob") == refused("closed")


def test_account_with_a_minimum_cannot_be_closed(send):
    minimum(send, 200)
    send("withdraw", amount=300)
    assert send("close") == refused("not_empty")
    minimum(send, 0)
    send("withdraw", amount=200)
    assert send("close") == OK


def test_stays_with_a_renamed_account_and_not_with_the_old_name(send):
    minimum(send, 200)
    send("rename", name="anna")
    assert send("available", "anna") == available(300)
    send("open")
    assert minimum(send, 0) == {"ok": True, "before": 0}


def test_undo(send):
    minimum(send, 200)
    send("undo")
    assert send("available") == available(500)
