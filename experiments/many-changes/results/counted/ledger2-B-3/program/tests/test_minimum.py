import pytest

from test_holds import available, bank, hold, refused, run  # noqa: F401


def set_minimum(bank, amount, account="ann", **more):
    return run(bank, "set_minimum", account=account, amount=amount, **more)


def withdraw(bank, amount):
    return run(bank, "withdraw", account="ann", amount=amount)


def test_answers_the_minimum_valid_until_then(bank):
    assert set_minimum(bank, 30) == {"ok": True, "before": 0}
    assert set_minimum(bank, 40) == {"ok": True, "before": 30}
    assert set_minimum(bank, 0) == {"ok": True, "before": 40}


@pytest.mark.parametrize("amount", [-1, None, True, "5", 5.0])
def test_bad_amount(bank, amount):
    assert set_minimum(bank, amount, "nobody") == refused("bad_amount")


def test_unknown_reserved_closed_and_owner(bank):
    assert set_minimum(bank, 0, "nobody") == refused("unknown_account")
    assert set_minimum(bank, 0, "bank") == refused("reserved")
    run(bank, "open", account="bob")
    run(bank, "close", account="bob")
    assert set_minimum(bank, 1, "bob") == refused("closed")
    run(bank, "set_owner", account="ann", owner="Ann")
    assert set_minimum(bank, 101) == refused("not_allowed")
    assert set_minimum(bank, 101, by="Ann") == refused("insufficient")
    assert set_minimum(bank, 100, by="Ann")["ok"]


def test_minimum_must_be_there_now_without_credit_and_holds(bank):
    run(bank, "set_limit", account="ann", limit=500)
    hold(bank, 40)
    assert set_minimum(bank, 61) == refused("insufficient")
    assert set_minimum(bank, 60)["ok"]
    assert available(bank) == 0


def test_zero_is_accepted_below_zero(bank):
    run(bank, "set_limit", account="ann", limit=50)
    withdraw(bank, 150)
    assert set_minimum(bank, 0) == {"ok": True, "before": 0}


def test_minimum_stays_and_credit_does_not_count(bank):
    run(bank, "set_limit", account="ann", limit=500)
    set_minimum(bank, 30)
    assert available(bank) == 70
    assert withdraw(bank, 71) == refused("insufficient")
    assert hold(bank, 71) == refused("insufficient")
    assert run(bank, "transfer", to="bank", amount=71,
               **{"from": "ann"}) == refused("insufficient")
    assert withdraw(bank, 70)["left"] == 0
    set_minimum(bank, 0)
    assert available(bank) == 530


def test_fee_must_leave_the_minimum_too(bank):
    run(bank, "set_fee", kind="withdraw", rate=1000)
    set_minimum(bank, 12)
    assert withdraw(bank, 81) == refused("insufficient")
    assert withdraw(bank, 80)["balance"] == 12


def test_limit_can_be_set_under_a_minimum(bank):
    set_minimum(bank, 30)
    assert run(bank, "set_limit", account="ann", limit=0)["ok"]


def test_capture_keeps_the_minimum(bank):
    set_minimum(bank, 30)
    hold(bank, 70)
    assert run(bank, "capture", hold=1) == {"ok": True, "left": 0}


def test_planned_payment_keeps_the_minimum(bank):
    set_minimum(bank, 30)
    run(bank, "schedule", to="bank", amount=71, day=2, **{"from": "ann"})
    assert run(bank, "next_day")["failed"] == [
        {"payment": 1, "error": "insufficient"}]


def test_account_with_a_minimum_cannot_be_closed(bank):
    set_minimum(bank, 100)
    assert run(bank, "close", account="ann") == refused("not_empty")


def test_rename_takes_the_minimum_along(bank):
    set_minimum(bank, 30)
    run(bank, "rename", account="ann", name="anna")
    run(bank, "open", account="ann")
    assert available(bank, "anna") == 70
    assert set_minimum(bank, 0)["before"] == 0


def test_undo_batch_and_audit(bank):
    set_minimum(bank, 30)
    run(bank, "undo")
    assert available(bank) == 100
    batch = [{"do": "set_minimum", "account": "ann", "amount": 30},
             {"do": "withdraw", "account": "ann", "amount": 71}]
    assert run(bank, "batch", commands=batch) == {
        "ok": False, "error": "insufficient", "at": 1}
    assert available(bank) == 100
    set_minimum(bank, 1)
    assert run(bank, "audit")["commands"][-1] == "set_minimum"
