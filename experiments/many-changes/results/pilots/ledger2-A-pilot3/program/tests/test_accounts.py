import pytest

from helpers import refused


@pytest.fixture
def run(ask_ann):
    return ask_ann


def test_open_starts_at_zero(run):
    assert run("open") == {"ok": True}
    assert run("balance") == {"ok": True, "balance": 0}


def test_open_twice_is_refused_and_keeps_balance(run):
    run("open")
    run("deposit", amount=5)
    assert run("open") == refused("exists")
    assert run("balance") == {"ok": True, "balance": 5}


def test_deposit_and_withdraw(run):
    run("open")
    assert run("deposit", amount=500) == {"ok": True, "balance": 500}
    assert run("withdraw", amount=200) == {"ok": True, "balance": 300, "left": 300}
    assert run("withdraw", amount=300) == {"ok": True, "balance": 0, "left": 0}


def test_overdraft_is_refused_and_changes_nothing(run):
    run("open")
    run("deposit", amount=10)
    assert run("withdraw", amount=11) == refused("insufficient")
    assert run("balance") == {"ok": True, "balance": 10}


def test_accounts_are_separate(run):
    run("open", "ann")
    run("open", "bob")
    run("deposit", "ann", amount=7)
    assert run("balance", "bob") == {"ok": True, "balance": 0}


@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, False, "5", None, [1]])
def test_bad_amount(run, amount):
    run("open")
    assert run("deposit", amount=amount) == refused("bad_amount")
    assert run("withdraw", amount=amount) == refused("bad_amount")
    assert run("balance") == {"ok": True, "balance": 0}


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
def test_unknown_account(run, do):
    assert run(do, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("do", ["shut", "", "Open", None, 3, ["open"], {}])
def test_unknown_command(run, do):
    assert run(do) == refused("unknown_command")


@pytest.mark.parametrize("do", ["open", "deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_name(run, do, name):
    assert run(do, name, amount=1) == refused("bad_name")


def test_blanks_around_name_are_dropped(run):
    assert run("open", "  ann ") == {"ok": True}
    assert run("open", "ann") == refused("exists")


def test_name_length_is_counted_without_blanks(run):
    assert run("open", "  " + "a" * 12 + "  ") == {"ok": True}


def test_unknown_command_comes_before_bad_name(run):
    assert run("nope", "", amount=0) == refused("unknown_command")


def test_bad_name_comes_before_bad_amount(run):
    assert run("deposit", "", amount=0) == refused("bad_name")


def test_bad_amount_comes_before_unknown_account(run):
    assert run("withdraw", amount=0) == refused("bad_amount")


@pytest.fixture
def transfer(run):
    """Ann holds 100 and Bob holds nothing."""
    run("open", "ann")
    run("open", "bob")
    run("deposit", "ann", amount=100)

    def send(source="ann", target="bob", amount=1):
        return run("transfer", **{"from": source, "to": target, "amount": amount})

    return send


def balances(run):
    return [run("balance", name)["balance"] for name in ("ann", "bob")]


@pytest.mark.parametrize("amount, left", [(40, 60), (100, 0)])
def test_transfer_moves_money(run, transfer, amount, left):
    assert transfer(amount=amount) == {"ok": True, "left": left}
    assert balances(run) == [left, amount]


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"amount": 101}, "insufficient"),
        ({"source": "eve"}, "unknown_account"),
        ({"target": "eve"}, "unknown_account"),
        ({"target": "eve", "amount": 101}, "unknown_account"),
        ({"target": " ann "}, "same_account"),
        ({"target": "ann", "amount": 101}, "same_account"),
        ({"source": "eve", "target": "eve"}, "same_account"),
        ({"target": "ann", "amount": 0}, "bad_amount"),
        ({"source": "", "amount": 0}, "bad_name"),
        ({"target": "a" * 13}, "bad_name"),
    ],
)
def test_refused_transfer_changes_nothing(run, transfer, fields, code):
    assert transfer(**fields) == refused(code)
    assert balances(run) == [100, 0]
