import pytest

# ann and bob, with the helpers of the basic tests.
from test_bank import accepted, refused, run, transfer


def set_minimum(bank, amount, account="ann", **fields):
    return run(bank, "set_minimum", account, amount=amount, **fields)


def available(bank):
    return run(bank, "available")["available"]


def test_answers_the_minimum_valid_until_then(bank):
    assert set_minimum(bank, 100) == accepted(before=0)
    assert set_minimum(bank, 30) == accepted(before=100)
    assert set_minimum(bank, 0) == accepted(before=30)


def test_the_minimum_stays_in_the_account(bank):
    set_minimum(bank, 30)
    assert available(bank) == 70
    assert run(bank, "withdraw", amount=71) == refused("insufficient")
    assert run(bank, "hold", amount=71) == refused("insufficient")
    assert run(bank, "withdraw", amount=70) == accepted(balance=30, left=0)


def test_transfer_and_fee_leave_the_minimum(two_accounts):
    set_minimum(two_accounts, 30)
    run(two_accounts, "set_fee", kind="transfer", rate=1000)
    assert transfer(two_accounts, amount=64) == refused("insufficient")
    assert transfer(two_accounts, amount=63) == accepted(left=0)


def test_credit_limit_does_not_count_until_the_minimum_is_0(bank):
    run(bank, "set_limit", limit=300)
    set_minimum(bank, 30)
    assert available(bank) == 70
    assert run(bank, "set_limit", limit=0) == accepted(before=300)
    assert run(bank, "set_limit", limit=500) == accepted(before=0)
    assert available(bank) == 70
    set_minimum(bank, 0)
    assert available(bank) == 600


@pytest.mark.parametrize("amount", [101, 1000])
def test_minimum_the_account_does_not_have(bank, amount):
    run(bank, "set_limit", limit=5000)
    assert set_minimum(bank, amount) == refused("insufficient")
    assert available(bank) == 5100


def test_money_on_hold_is_not_there_for_the_minimum(bank):
    run(bank, "hold", amount=40)
    assert set_minimum(bank, 61) == refused("insufficient")
    assert set_minimum(bank, 60) == accepted(before=0)
    assert run(bank, "capture", hold=1) == accepted(left=0)


def test_minimum_0_is_accepted_below_zero(bank):
    run(bank, "set_limit", limit=300)
    run(bank, "withdraw", amount=150)
    assert set_minimum(bank, 0) == accepted(before=0)


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, "5", None])
def test_bad_amount_wins_over_unknown_account(bank, amount):
    assert set_minimum(bank, amount, "bob") == refused("bad_amount")


def test_refusals(bank):
    assert set_minimum(bank, 1, "bob") == refused("unknown_account")
    assert set_minimum(bank, 1, "bank") == refused("reserved")
    run(bank, "set_owner", owner="Ann Lee")
    assert set_minimum(bank, 500) == refused("not_allowed")
    assert set_minimum(bank, 1, by="Ann Lee") == accepted(before=0)


def test_closed_account(bank):
    run(bank, "withdraw", amount=100)
    run(bank, "close")
    assert set_minimum(bank, 0) == refused("closed")


def test_account_with_a_minimum_cannot_be_closed(bank):
    set_minimum(bank, 100)
    assert run(bank, "close") == refused("not_empty")


def test_frozen_account_can_be_given_a_minimum(bank):
    run(bank, "freeze")
    assert set_minimum(bank, 30) == accepted(before=0)


def test_minimum_stays_through_rename_and_can_be_undone(bank):
    set_minimum(bank, 30)
    run(bank, "rename", name="anna")
    assert run(bank, "available", "anna") == accepted(available=70)
    run(bank, "undo")
    run(bank, "undo")
    assert available(bank) == 100
    assert run(bank, "audit")["commands"] == ["open", "deposit"]


def test_planned_payment_respects_the_minimum(two_accounts):
    run(two_accounts, "schedule", None, **{"from": "ann"}, to="bob", amount=80, day=2)
    set_minimum(two_accounts, 30)
    assert run(two_accounts, "next_day")["failed"] == [
        {"payment": 1, "error": "insufficient"}
    ]
