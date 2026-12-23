import pytest

from bank import Bank
from commands import execute


@pytest.fixture
def bank():
    bank = Bank()
    run(bank, "open", account="ann")
    run(bank, "deposit", account="ann", amount=100)
    return bank


def run(bank, do, **fields):
    return execute(bank, {"do": do, **fields})


def refused(code):
    return {"ok": False, "error": code}


def hold(bank, amount, account="ann"):
    return run(bank, "hold", account=account, amount=amount)


def available(bank, account="ann"):
    return run(bank, "available", account=account)["available"]


def test_holds_are_numbered_over_all_accounts_and_listed_highest_first(bank):
    assert hold(bank, 10) == {"ok": True, "hold": 1}
    assert hold(bank, 5, "bank") == {"ok": True, "hold": 2}
    assert hold(bank, 20) == {"ok": True, "hold": 3}
    newest = {"hold": 3, "amount": 20}
    assert run(bank, "holds", account="ann")["holds"] == [
        newest, {"hold": 1, "amount": 10}]
    assert run(bank, "holds", account="ann", first=1)["holds"] == [newest]


def test_hold_leaves_balance_but_not_available(bank):
    hold(bank, 60)
    assert run(bank, "balance", account="ann")["balance"] == 100
    assert available(bank) == 40
    assert hold(bank, 41) == refused("insufficient")
    assert hold(bank, 40) == {"ok": True, "hold": 2}


def test_held_money_cannot_be_withdrawn_or_transferred(bank):
    hold(bank, 60)
    assert run(bank, "withdraw", account="ann", amount=41) == refused(
        "insufficient")
    assert run(bank, "transfer", to="bank", amount=41,
               **{"from": "ann"}) == refused("insufficient")
    assert run(bank, "withdraw", account="ann", amount=40)["left"] == 0


def test_holds_count_for_fees_and_credit_limits(bank):
    run(bank, "set_limit", account="ann", limit=50)
    hold(bank, 130)
    assert available(bank) == 20
    assert run(bank, "set_limit", account="ann", limit=29) == refused(
        "insufficient")
    assert run(bank, "set_limit", account="ann", limit=30)["ok"]
    run(bank, "set_fee", kind="withdraw", rate=1)
    assert run(bank, "withdraw", account="ann", amount=1) == refused(
        "insufficient")


def test_release_frees_the_money(bank):
    hold(bank, 60)
    assert run(bank, "release", hold=1) == {"ok": True}
    assert available(bank) == 100
    assert run(bank, "release", hold=1) == refused("unknown_hold")
    assert run(bank, "capture", hold=1) == refused("unknown_hold")
    assert hold(bank, 1)["hold"] == 2


def test_capture_takes_the_money_without_fee(bank):
    run(bank, "set_fee", kind="withdraw", rate=10000)
    hold(bank, 60)
    assert run(bank, "capture", hold=1) == {"ok": True, "left": 40}
    assert run(bank, "history", account="ann")["entries"][-1] == {
        "number": 2, "kind": "capture", "amount": -60, "balance": 40,
        "day": 1}
    assert run(bank, "holds", account="ann")["holds"] == []
    assert run(bank, "capture", hold=1) == refused("unknown_hold")


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_only_the_number_of_an_open_hold_is_known(bank, number):
    hold(bank, 1)
    assert run(bank, "release", hold=number) == refused("unknown_hold")
    assert run(bank, "capture", hold=number) == refused("unknown_hold")


def test_frozen_account_allows_hold_and_release_but_not_capture(bank):
    run(bank, "freeze", account="ann")
    assert hold(bank, 10)["ok"]
    assert run(bank, "capture", hold=1) == refused("frozen")
    assert available(bank) == 90
    assert run(bank, "release", hold=1) == {"ok": True}


def test_account_with_a_hold_cannot_be_closed(bank):
    run(bank, "open", account="bo")
    run(bank, "set_limit", account="bo", limit=5)
    hold(bank, 5, "bo")
    assert run(bank, "close", account="bo") == refused("not_empty")
    run(bank, "release", hold=1)
    assert run(bank, "close", account="bo") == {"ok": True}
    for do in ("holds", "available"):
        assert run(bank, do, account="bo") == refused("closed")
    assert hold(bank, 1, "bo") == refused("closed")


def test_bank_has_no_end(bank):
    assert hold(bank, 500, "bank")["ok"]
    assert available(bank, "bank") is None
    assert run(bank, "capture", hold=1) == {"ok": True, "left": None}


def test_errors_and_audit(bank):
    assert hold(bank, 0, "zed") == refused("bad_amount")
    assert hold(bank, 1, "zed") == refused("unknown_account")
    for do in ("holds", "available"):
        assert run(bank, do, account="zed") == refused("unknown_account")
    hold(bank, 1)
    run(bank, "release", hold=1)
    hold(bank, 1)
    run(bank, "capture", hold=2)
    available(bank)
    run(bank, "holds", account="ann")
    assert run(bank, "audit")["commands"][2:] == [
        "hold", "release", "hold", "capture"]
