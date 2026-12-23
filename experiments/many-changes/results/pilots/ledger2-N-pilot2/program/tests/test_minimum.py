import pytest
from helpers import OK, balance, refused, transfer


def set_minimum(run, amount, account="ann", **more):
    return run("set_minimum", account=account, amount=amount, **more)


def available(run, account="ann"):
    return run("available", account=account)["available"]


def test_answers_with_the_minimum_valid_until_then(ann):
    assert set_minimum(ann, 200) == {"ok": True, "before": 0}
    assert set_minimum(ann, 500, account=" ann ") == {"ok": True, "before": 200}
    assert set_minimum(ann, 0) == {"ok": True, "before": 500}


@pytest.mark.parametrize("amount", [-1, 1.0, True, "1", None])
def test_bad_amount(ann, amount):
    assert set_minimum(ann, amount) == refused("bad_amount")


def test_errors_and_their_order(ann):
    assert set_minimum(ann, -1, account=" ") == refused("bad_name")
    assert set_minimum(ann, 1, account="eve") == refused("unknown_account")
    assert set_minimum(ann, 0, account="bank") == refused("reserved")
    ann("close", account="bob")
    assert set_minimum(ann, 1, account="bob") == refused("closed")


def test_needs_the_owner(ann):
    ann("set_owner", account="ann", owner="Ann")
    assert set_minimum(ann, 900) == refused("not_allowed")
    assert set_minimum(ann, 100, by="Ann") == {"ok": True, "before": 0}


def test_minimum_the_account_does_not_have(ann):
    ann("set_limit", account="ann", limit=300)
    ann("hold", account="ann", amount=100)
    assert set_minimum(ann, 401) == refused("insufficient")
    assert set_minimum(ann, 400) == {"ok": True, "before": 0}


def test_zero_is_accepted_on_credit(ann):
    ann("set_limit", account="ann", limit=300)
    ann("withdraw", account="ann", amount=600)
    assert set_minimum(ann, 1) == refused("insufficient")
    assert set_minimum(ann, 0) == {"ok": True, "before": 0}


def test_credit_does_not_count_while_there_is_a_minimum(ann):
    ann("set_limit", account="ann", limit=300)
    set_minimum(ann, 200)
    assert available(ann) == 300
    assert ann("withdraw", account="ann", amount=301) == refused("insufficient")
    assert transfer(ann, "ann", "bob", 301) == refused("insufficient")
    assert ann("hold", account="ann", amount=301) == refused("insufficient")
    reply = ann("withdraw", account="ann", amount=300)
    assert reply == {"ok": True, "balance": 200, "left": 0}
    set_minimum(ann, 0)
    assert available(ann) == 500


def test_holds_and_fees_leave_the_minimum(ann):
    set_minimum(ann, 200)
    ann("set_fee", kind="withdraw", rate=1000)
    ann("hold", account="ann", amount=190)
    assert ann("withdraw", account="ann", amount=101) == refused("insufficient")
    assert ann("withdraw", account="ann", amount=100)["left"] == 0
    assert ann("capture", hold=1) == {"ok": True, "left": 0}
    assert balance(ann) == 200


def test_planned_payment_leaves_the_minimum(ann):
    ann("schedule", **{"from": "ann", "to": "bob"}, amount=301, day=2)
    set_minimum(ann, 200)
    assert ann("next_day")["failed"] == [{"payment": 1, "error": "insufficient"}]


def test_frozen_account_can_get_a_minimum(ann):
    ann("freeze", account="ann")
    assert set_minimum(ann, 200) == {"ok": True, "before": 0}


def test_cannot_be_closed_with_a_minimum(ann):
    set_minimum(ann, 200)
    assert ann("close", account="ann") == refused("not_empty")


def test_rename_keeps_the_minimum(ann):
    set_minimum(ann, 200)
    ann("rename", account="ann", name="anna")
    assert available(ann, "anna") == 300
    ann("open", account="ann")
    assert set_minimum(ann, 0) == {"ok": True, "before": 0}


def test_undo_and_audit(ann):
    set_minimum(ann, 200)
    assert ann("audit")["commands"][-1] == "set_minimum"
    assert ann("undo") == OK
    assert available(ann) == 500
