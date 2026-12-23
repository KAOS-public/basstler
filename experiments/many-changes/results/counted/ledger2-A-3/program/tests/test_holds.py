import pytest

# `run` is a fixture: `ann` holds 1000 cents, `bob` nothing.
from test_fees import balance, changes, ok, refused, run, set_fee, transfer, withdraw


def hold(run, amount, name="ann"):
    return run("hold", account=name, amount=amount)


def holds(run, name="ann", **fields):
    return run("holds", account=name, **fields)


def available(run, name="ann"):
    return run("available", account=name)


def set_limit(run, limit, name="ann"):
    return run("set_limit", account=name, limit=limit)


def end(run, do, number=1):
    return run(do, hold=number)


def item(number, amount):
    return {"hold": number, "amount": amount}


def test_holds_are_numbered_over_all_accounts_and_listed_highest_first(run):
    run("deposit", account="bob", amount=10)
    assert hold(run, 100) == ok(hold=1)
    assert hold(run, 5, "bob") == ok(hold=2)
    assert hold(run, 200) == ok(hold=3)
    assert holds(run) == ok(holds=[item(3, 200), item(1, 100)])
    assert holds(run, first=1) == ok(holds=[item(3, 200)])
    assert holds(run, "bob") == ok(holds=[item(2, 5)])


def test_hold_changes_no_balance_and_records_no_entry(run):
    hold(run, 100)
    assert balance(run, "ann") == 1000
    assert changes(run, "ann") == [(1, "deposit", 1000, 1000)]
    assert available(run) == ok(available=900)


def test_available_counts_the_limit_and_the_holds(run):
    set_limit(run, 50)
    assert hold(run, 1050) == ok(hold=1)
    assert available(run) == ok(available=0)
    assert hold(run, 1) == refused("insufficient")


@pytest.mark.parametrize("pay", [withdraw, transfer, hold])
def test_money_on_hold_cannot_be_used(run, pay):
    hold(run, 600)
    assert pay(run, 401) == refused("insufficient")
    assert pay(run, 400)["ok"]


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_money_on_hold_cannot_pay_a_fee(run, pay):
    set_fee(run, 1000, pay.__name__)
    hold(run, 900)
    assert pay(run, 91) == refused("insufficient")
    assert pay(run, 90)["ok"]
    assert available(run) == ok(available=1)


def test_left_counts_the_holds(run):
    hold(run, 600)
    assert withdraw(run, 100) == ok(balance=900, left=300)
    assert transfer(run, 100) == ok(left=200)


def test_limit_cannot_be_lowered_into_the_holds(run):
    set_limit(run, 100)
    hold(run, 1060)
    assert set_limit(run, 59) == refused("insufficient")
    assert set_limit(run, 60) == ok(before=100)


def test_release_frees_the_money(run):
    hold(run, 600)
    assert end(run, "release") == ok()
    assert available(run) == ok(available=1000)
    assert holds(run) == ok(holds=[])
    assert hold(run, 1) == ok(hold=2)


def test_capture_takes_the_money_without_a_fee(run):
    set_fee(run, 1000)
    set_fee(run, 1000, "transfer")
    hold(run, 1000)
    assert end(run, "capture") == ok(left=0)
    assert changes(run, "ann")[1:] == [(2, "capture", -1000, 0)]
    assert changes(run, "bank") == []
    assert holds(run) == ok(holds=[])


def test_capture_may_use_the_limit_and_keeps_other_holds(run):
    set_limit(run, 100)
    hold(run, 1050)
    hold(run, 50)
    assert end(run, "capture") == ok(left=0)
    assert balance(run, "ann") == -50
    assert holds(run) == ok(holds=[item(2, 50)])


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, -1, True, 1.0, "1", None, [], {}])
def test_unknown_hold(run, do, number):
    hold(run, 10)
    assert end(run, do, number) == refused("unknown_hold")
    assert holds(run) == ok(holds=[item(1, 10)])


@pytest.mark.parametrize("first_end", ["release", "capture"])
@pytest.mark.parametrize("do", ["release", "capture"])
def test_ended_hold_is_unknown(run, first_end, do):
    hold(run, 10)
    end(run, first_end)
    assert end(run, do) == refused("unknown_hold")


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_bad_amount_comes_first(run, amount):
    assert hold(run, amount, "eve") == refused("bad_amount")


@pytest.mark.parametrize("do", ["holds", "available"])
def test_unknown_account(run, do):
    assert run(do, account="eve") == refused("unknown_account")
    assert hold(run, 1, "eve") == refused("unknown_account")


def test_account_with_a_hold_cannot_be_closed(run):
    set_limit(run, 10, "bob")
    hold(run, 5, "bob")
    assert run("close", account="bob") == refused("not_empty")
    end(run, "release")
    assert run("close", account="bob") == ok()
    assert holds(run, "bob") == ok(holds=[])


def test_frozen_account_may_hold_and_release_but_not_capture(run):
    hold(run, 10)
    run("freeze", account="ann")
    assert hold(run, 10) == ok(hold=2)
    assert end(run, "capture") == refused("frozen")
    assert holds(run) == ok(holds=[item(2, 10), item(1, 10)])
    assert end(run, "release") == ok()


def test_bank_holds_without_bound(run):
    assert hold(run, 500, "bank") == ok(hold=1)
    assert available(run, "bank") == ok(available=None)
    assert end(run, "capture") == ok(left=None)
    assert balance(run, "bank") == -500


def test_only_the_changing_commands_are_audited(run):
    hold(run, 1)
    hold(run, 1)
    end(run, "release")
    end(run, "capture", 2)
    end(run, "capture", 2)
    holds(run)
    available(run)
    commands = run("audit")["commands"]
    assert commands[-4:] == ["hold", "hold", "release", "capture"]
