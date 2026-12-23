import pytest

from commands import answer
from journal import Journal


@pytest.fixture
def run():
    journal = Journal()

    def run(do, **fields):
        return answer(journal, {"do": do, **fields})

    run("open", account="ann")
    run("deposit", account="ann", amount=500)
    return run


def error(code):
    return {"ok": False, "error": code}


def hold(run, amount, account="ann"):
    return run("hold", account=account, amount=amount)


def available(run, account="ann"):
    return run("available", account=account)["available"]


def test_hold_numbers_run_over_all_accounts_and_are_not_reused(run):
    assert hold(run, 100) == {"ok": True, "hold": 1}
    assert hold(run, 1, "bank") == {"ok": True, "hold": 2}
    run("release", hold=2)
    assert hold(run, 9999) == error("insufficient")
    assert hold(run, 100) == {"ok": True, "hold": 3}


def test_hold_keeps_balance_and_lowers_available(run):
    hold(run, 100)
    assert run("balance", account="ann") == {"ok": True, "balance": 500}
    assert available(run) == 400
    assert len(run("history", account="ann")["entries"]) == 1


def test_held_money_cannot_be_used(run):
    run("open", account="bob")
    hold(run, 100)
    assert run("withdraw", account="ann", amount=401) == error("insufficient")
    moved = run("transfer", **{"from": "ann", "to": "bob", "amount": 401})
    assert moved == error("insufficient")
    assert hold(run, 401) == error("insufficient")
    assert run("withdraw", account="ann", amount=400)["left"] == 0


def test_fee_must_fit_beside_the_holds(run):
    run("set_fee", kind="withdraw", rate=100)
    hold(run, 400)
    assert run("withdraw", account="ann", amount=100) == error("insufficient")


def test_set_limit_counts_holds(run):
    run("set_limit", account="ann", limit=100)
    hold(run, 550)
    assert run("set_limit", account="ann", limit=49) == error("insufficient")
    assert run("set_limit", account="ann", limit=50) == {"ok": True, "before": 100}
    assert available(run) == 0


def test_release_frees_the_money(run):
    hold(run, 100)
    assert run("release", hold=1) == {"ok": True}
    assert available(run) == 500


def test_capture_takes_the_money_without_fee(run):
    run("set_fee", kind="withdraw", rate=100)
    hold(run, 100)
    hold(run, 50)
    assert run("capture", hold=1) == {"ok": True, "left": 350}
    entries = run("history", account="ann")["entries"]
    assert entries[1:] == [
        {"number": 2, "kind": "capture", "amount": -100, "balance": 400, "day": 1}
    ]
    assert run("total")["total"] == 400


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1]])
def test_hold_that_does_not_exist(run, do, number):
    hold(run, 100)
    assert run(do, hold=number) == error("unknown_hold")


@pytest.mark.parametrize("ending", ["release", "capture"])
def test_ended_hold_is_unknown(run, ending):
    hold(run, 100)
    run(ending, hold=1)
    assert run("release", hold=1) == error("unknown_hold")
    assert run("capture", hold=1) == error("unknown_hold")


def test_holds_are_listed_highest_first(run):
    hold(run, 100)
    hold(run, 1, "bank")
    hold(run, 200)
    both = [{"hold": 3, "amount": 200}, {"hold": 1, "amount": 100}]
    assert run("holds", account="ann") == {"ok": True, "holds": both}
    assert run("holds", account="ann", first=1)["holds"] == both[:1]
    assert run("holds", account="ann", first=0) == error("bad_amount")


def test_bank_has_no_end(run):
    assert hold(run, 10**30, "bank") == {"ok": True, "hold": 1}
    assert available(run, "bank") is None
    assert run("capture", hold=1) == {"ok": True, "left": None}


def test_frozen_account(run):
    hold(run, 100)
    run("freeze", account="ann")
    assert hold(run, 100) == {"ok": True, "hold": 2}
    assert run("release", hold=2) == {"ok": True}
    assert run("capture", hold=1) == error("frozen")
    assert run("holds", account="ann")["holds"] == [{"hold": 1, "amount": 100}]
    assert available(run) == 400


def test_account_with_a_hold_cannot_be_closed(run):
    run("open", account="bob")
    run("set_limit", account="bob", limit=10)
    hold(run, 10, "bob")
    assert run("close", account="bob") == error("not_empty")
    run("release", hold=1)
    assert run("close", account="bob") == {"ok": True}
    assert hold(run, 1, "bob") == error("closed")
    assert run("holds", account="bob") == error("closed")
    assert run("available", account="bob") == error("closed")


@pytest.mark.parametrize("do", ["hold", "holds", "available"])
def test_unknown_account(run, do):
    assert run(do, account=" ann", amount=1) == error("unknown_account")


def test_only_changing_commands_are_audited(run):
    hold(run, 1)
    hold(run, 1)
    run("holds", account="ann")
    available(run)
    run("release", hold=1)
    run("capture", hold=2)
    listed = run("audit")["commands"]
    assert listed == ["open", "deposit", "hold", "hold", "release", "capture"]


@pytest.mark.parametrize("amount", [0, -1, 2.0, "1", True, None])
def test_hold_checks_the_amount_before_the_account(run, amount):
    assert hold(run, amount, "eve") == error("bad_amount")
