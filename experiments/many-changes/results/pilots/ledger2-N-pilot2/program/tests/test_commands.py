import pytest
from helpers import refused, transfer


def test_open_starts_at_zero(run):
    assert run("open", account="ann") == {"ok": True}
    assert run("balance", account="ann") == {"ok": True, "balance": 0}


def test_open_refuses_name_in_use(run):
    run("open", account="ann")
    assert run("open", account="ann") == refused("exists")


def test_deposit_and_withdraw(run):
    run("open", account="ann")
    assert run("deposit", account="ann", amount=500) == {"ok": True, "balance": 500}
    reply = run("withdraw", account="ann", amount=200)
    assert reply == {"ok": True, "balance": 300, "left": 300}
    reply = run("withdraw", account="ann", amount=300)
    assert reply == {"ok": True, "balance": 0, "left": 0}


def test_overdraw_is_refused_and_changes_nothing(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=5)
    assert run("withdraw", account="ann", amount=6) == refused("insufficient")
    assert run("balance", account="ann") == {"ok": True, "balance": 5}


@pytest.mark.parametrize("amount", [0, -1, 1.5, 5.0, True, "5", None, [1]])
@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount(run, do, amount):
    run("open", account="ann")
    assert run(do, account="ann", amount=amount) == refused("bad_amount")


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
def test_unknown_account(run, do):
    assert run(do, account="bob", amount=1) == refused("unknown_account")


@pytest.mark.parametrize("do", ["shut", "", "Open", None, 1, ["open"]])
def test_unknown_command(run, do):
    assert run(do, account="", amount=0) == refused("unknown_command")


@pytest.mark.parametrize("do", ["open", "deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_name_comes_before_bad_amount(run, do, name):
    assert run(do, account=name, amount=0) == refused("bad_name")


def test_blanks_around_names_are_dropped(run):
    assert run("open", account="  ann\t") == {"ok": True}
    assert run("open", account="ann") == refused("exists")
    assert run("balance", account=" ann ") == {"ok": True, "balance": 0}


def test_name_length_is_measured_after_dropping_blanks(run):
    assert run("open", account=" " + "a" * 12 + " ") == {"ok": True}


def test_bad_amount_comes_before_unknown_account(run):
    assert run("withdraw", account="bob", amount=0) == refused("bad_amount")


@pytest.fixture
def pair(run):
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    return run


def balances(run):
    return [run("balance", account=name)["balance"] for name in ("ann", "bob")]


def test_transfer_moves_money(pair):
    assert transfer(pair, "ann", "bob", 100) == {"ok": True, "left": 400}
    assert balances(pair) == [400, 100]
    assert transfer(pair, " ann ", "bob\t", 400) == {"ok": True, "left": 0}
    assert balances(pair) == [0, 500]


@pytest.mark.parametrize(
    "source, target, amount, code",
    [
        ("ann", "bob", 501, "insufficient"),
        ("ann", " ann ", 1, "same_account"),
        ("ann", "ann", 501, "same_account"),
        ("eve", "eve", 1, "unknown_account"),
        ("eve", "bob", 1, "unknown_account"),
        ("ann", "eve", 501, "unknown_account"),
        ("eve", "bob", 0, "bad_amount"),
        ("ann", "ann", 0, "bad_amount"),
        ("", "bob", 0, "bad_name"),
        ("ann", "a" * 13, 0, "bad_name"),
    ],
)
def test_refused_transfer_changes_nothing(pair, source, target, amount, code):
    assert transfer(pair, source, target, amount) == refused(code)
    assert balances(pair) == [500, 0]
