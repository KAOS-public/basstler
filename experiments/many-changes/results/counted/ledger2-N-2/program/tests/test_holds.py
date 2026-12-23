import pytest

from commands import answer


def run(bank, do, **more):
    return answer(bank, {"do": do, **more})


def hold(bank, amount=100, account="ann"):
    return run(bank, "hold", account=account, amount=amount)


def available(bank, account="ann"):
    return run(bank, "available", account=account)


def holds(bank, account="ann", **more):
    return run(bank, "holds", account=account, **more)


def balance(bank, account="ann"):
    return run(bank, "balance", account=account)["balance"]


def refused(code):
    return {"ok": False, "error": code}


def test_holds_are_numbered_over_all_accounts_and_listed_highest_first(bank):
    assert hold(bank, 100) == {"ok": True, "hold": 1}
    assert hold(bank, 5, "bank") == {"ok": True, "hold": 2}
    assert hold(bank, 501) == refused("insufficient")
    assert hold(bank, 200) == {"ok": True, "hold": 3}
    expected = [{"hold": 3, "amount": 200}, {"hold": 1, "amount": 100}]
    assert holds(bank) == {"ok": True, "holds": expected}
    assert holds(bank, first=1) == {"ok": True, "holds": expected[:1]}
    assert holds(bank, first=0) == refused("bad_amount")


def test_hold_keeps_the_balance_and_lowers_what_is_available(bank):
    run(bank, "set_limit", account="ann", limit=50)
    hold(bank, 550)
    assert balance(bank) == 500
    assert available(bank) == {"ok": True, "available": 0}
    assert hold(bank, 1) == refused("insufficient")
    assert len(run(bank, "history", account="ann")["entries"]) == 1


def test_held_money_cannot_be_withdrawn_or_transferred(bank):
    hold(bank, 400)
    assert run(bank, "withdraw", account="ann", amount=101) == refused("insufficient")
    transfer = {"from": "ann", "to": "bob"}
    assert run(bank, "transfer", **transfer, amount=101) == refused("insufficient")
    assert run(bank, "transfer", **transfer, amount=60) == {"ok": True, "left": 40}
    withdrawn = run(bank, "withdraw", account="ann", amount=40)
    assert withdrawn == {"ok": True, "balance": 400, "left": 0}


def test_held_money_cannot_pay_a_fee(bank):
    run(bank, "set_fee", kind="withdraw", rate=1000)
    hold(bank, 400)
    assert run(bank, "withdraw", account="ann", amount=100) == refused("insufficient")


def test_limit_must_cover_the_holds(bank):
    run(bank, "set_limit", account="ann", limit=100)
    hold(bank, 560)
    assert run(bank, "set_limit", account="ann", limit=59) == refused("insufficient")
    assert run(bank, "set_limit", account="ann", limit=60)["ok"]


def test_release_frees_the_money_once(bank):
    hold(bank)
    assert run(bank, "release", hold=1) == {"ok": True}
    assert available(bank) == {"ok": True, "available": 500}
    assert holds(bank) == {"ok": True, "holds": []}
    assert run(bank, "release", hold=1) == refused("unknown_hold")
    assert run(bank, "capture", hold=1) == refused("unknown_hold")


def test_capture_takes_the_money_without_a_fee(bank):
    run(bank, "set_fee", kind="withdraw", rate=1000)
    hold(bank, 100)
    hold(bank, 50)
    assert run(bank, "capture", hold=1) == {"ok": True, "left": 350}
    assert balance(bank) == 400
    assert balance(bank, "bank") == 0
    last = run(bank, "history", account="ann")["entries"][-1]
    assert last == {"number": 2, "kind": "capture", "amount": -100, "balance": 400, "day": 1}
    assert run(bank, "capture", hold=1) == refused("unknown_hold")


def test_bank_holds_without_bound(bank):
    hold(bank, 10**30, "bank")
    assert available(bank, "bank") == {"ok": True, "available": None}
    assert run(bank, "capture", hold=1) == {"ok": True, "left": None}
    assert balance(bank, "bank") == -(10**30)


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [2, 0, -1, True, 1.0, "1", None, [], {}])
def test_unknown_hold(bank, do, number):
    hold(bank)
    assert run(bank, do, hold=number) == refused("unknown_hold")
    assert available(bank) == {"ok": True, "available": 400}


def test_frozen_account_allows_holds_but_no_capture(bank):
    run(bank, "freeze", account="ann")
    assert hold(bank)["ok"]
    assert run(bank, "capture", hold=1) == refused("frozen")
    assert holds(bank)["holds"] == [{"hold": 1, "amount": 100}]
    assert available(bank) == {"ok": True, "available": 400}
    assert run(bank, "release", hold=1) == {"ok": True}


def test_account_with_a_hold_cannot_be_closed(bank):
    run(bank, "set_limit", account="bob", limit=10)
    hold(bank, 10, "bob")
    assert run(bank, "close", account="bob") == refused("not_empty")
    run(bank, "release", hold=1)
    assert run(bank, "close", account="bob") == {"ok": True}


@pytest.mark.parametrize("do", ["hold", "holds", "available"])
def test_unknown_and_closed_accounts(bank, do):
    run(bank, "close", account="bob")
    assert run(bank, do, account="bob", amount=1) == refused("closed")
    assert run(bank, do, account="eve", amount=1) == refused("unknown_account")


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5"])
def test_bad_hold_amount(bank, amount):
    assert hold(bank, amount, "eve") == refused("bad_amount")


def test_audit_lists_the_changing_hold_commands(bank):
    hold(bank)
    hold(bank)
    holds(bank)
    available(bank)
    run(bank, "release", hold=1)
    run(bank, "capture", hold=2)
    commands = run(bank, "audit")["commands"]
    assert commands[3:] == ["hold", "hold", "release", "capture"]
