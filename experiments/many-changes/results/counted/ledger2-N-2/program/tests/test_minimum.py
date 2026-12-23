import pytest

from helpers import ask, ok


def refused(code):
    return {"ok": False, "error": code}


def set_minimum(bank, amount, account="ann", **more):
    return ask(bank, "set_minimum", account=account, amount=amount, **more)


def available(bank, account="ann"):
    return ok(bank, "available", account=account)["available"]


def test_answers_the_minimum_until_now(bank):
    assert set_minimum(bank, 200) == {"ok": True, "before": 0}
    assert set_minimum(bank, 500) == {"ok": True, "before": 200}
    assert set_minimum(bank, 0) == {"ok": True, "before": 500}
    assert available(bank) == 500


@pytest.mark.parametrize("amount", [-1, 1.0, True, "5", None])
def test_bad_amount(bank, amount):
    assert set_minimum(bank, amount, "eve") == refused("bad_amount")


def test_refused_accounts(bank):
    ok(bank, "close", account="bob")
    assert set_minimum(bank, 0, "eve") == refused("unknown_account")
    assert set_minimum(bank, 0, "bank") == refused("reserved")
    assert set_minimum(bank, 1, "bob") == refused("closed")


def test_only_the_owner_may_set_it(bank):
    ok(bank, "set_owner", account="ann", owner="Ann")
    assert set_minimum(bank, 501) == refused("not_allowed")
    assert set_minimum(bank, 1, by="Ann")["ok"]


def test_the_account_must_have_it_now_without_credit_or_held_money(bank):
    ok(bank, "set_limit", account="ann", limit=1000)
    ok(bank, "hold", account="ann", amount=100)
    assert set_minimum(bank, 401) == refused("insufficient")
    assert set_minimum(bank, 400)["ok"]
    assert available(bank) == 0


def test_zero_is_accepted_while_using_credit(bank):
    ok(bank, "set_limit", account="bob", limit=10)
    ok(bank, "withdraw", account="bob", amount=5)
    assert set_minimum(bank, 0, "bob")["ok"]


def test_minimum_stays_and_credit_does_not_count(bank):
    ok(bank, "set_limit", account="ann", limit=1000)
    set_minimum(bank, 200)
    assert available(bank) == 300
    for do, fields in (
        ("withdraw", {"account": "ann"}),
        ("transfer", {"from": "ann", "to": "bob"}),
        ("hold", {"account": "ann"}),
    ):
        assert ask(bank, do, amount=301, **fields) == refused("insufficient")
    assert ok(bank, "withdraw", account="ann", amount=300)["left"] == 0
    set_minimum(bank, 0)
    assert available(bank) == 1200


def test_fee_must_leave_the_minimum(bank):
    ok(bank, "set_fee", kind="withdraw", rate=1000)
    set_minimum(bank, 400)
    assert ask(bank, "withdraw", account="ann", amount=100) == refused("insufficient")
    assert ok(bank, "withdraw", account="ann", amount=90)["left"] == 1


def test_planned_payment_keeps_the_minimum(bank):
    ok(bank, "schedule", **{"from": "ann", "to": "bob"}, amount=301, day=2)
    set_minimum(bank, 200)
    failed = ok(bank, "next_day")["failed"]
    assert failed == [{"payment": 1, "error": "insufficient"}]


def test_capture_of_an_earlier_hold_leaves_the_minimum(bank):
    ok(bank, "hold", account="ann", amount=300)
    set_minimum(bank, 200)
    assert ok(bank, "capture", hold=1) == {"left": 0}


def test_account_with_a_minimum_cannot_be_closed(bank):
    set_minimum(bank, 500)
    assert ask(bank, "close", account="ann") == refused("not_empty")


def test_frozen_account_and_rename_keep_the_minimum(bank):
    ok(bank, "freeze", account="ann")
    assert set_minimum(bank, 200)["ok"]
    ok(bank, "rename", account="ann", name="anna")
    ok(bank, "open", account="ann")
    assert available(bank, "anna") == 300
    assert set_minimum(bank, 0) == {"ok": True, "before": 0}


def test_undo_takes_the_minimum_back(bank):
    set_minimum(bank, 200)
    set_minimum(bank, 300)
    ok(bank, "undo")
    assert available(bank) == 300
    assert ok(bank, "audit")["commands"][-1] == "set_minimum"


def test_refused_batch_leaves_no_minimum(bank):
    commands = [
        {"do": "set_minimum", "account": "ann", "amount": 200},
        {"do": "withdraw", "account": "ann", "amount": 301},
    ]
    assert ask(bank, "batch", commands=commands)["at"] == 1
    assert available(bank) == 500
