import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bank import Bank  # noqa: E402

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def ask(bank, do, account="ann", **fields):
    return bank.answer({"do": do, "account": account, **fields})


def refused(code):
    return {"ok": False, "error": code}


def balance_of(amount):
    return {"ok": True, "balance": amount}


def withdrawn(balance):
    return {"ok": True, "balance": balance, "left": balance}


def transfer(bank, source="ann", target="bob", amount=1):
    command = {"do": "transfer", "from": source, "to": target}
    return bank.answer({**command, "amount": amount})


@pytest.fixture
def bank():
    bank = Bank()
    assert ask(bank, "open") == {"ok": True}
    return bank


def test_new_account_is_empty(bank):
    assert ask(bank, "balance") == balance_of(0)


def test_deposit_and_withdraw(bank):
    assert ask(bank, "deposit", amount=500) == balance_of(500)
    assert ask(bank, "withdraw", amount=200) == withdrawn(300)
    assert ask(bank, "withdraw", amount=300) == withdrawn(0)
    assert ask(bank, "balance") == balance_of(0)


def test_overdraft_is_refused_and_changes_nothing(bank):
    ask(bank, "deposit", amount=10)
    assert ask(bank, "withdraw", amount=11) == refused("insufficient")
    assert ask(bank, "balance") == balance_of(10)


def test_name_in_use(bank):
    ask(bank, "deposit", amount=10)
    assert ask(bank, "open") == refused("exists")
    assert ask(bank, "open", " ann ") == refused("exists")
    assert ask(bank, "balance") == balance_of(10)


def test_open_drops_blanks_around_the_name(bank):
    assert ask(bank, "open", "  bob  ") == {"ok": True}
    assert ask(bank, "balance", "bob") == balance_of(0)


@pytest.mark.parametrize("name", ["a", "a" * 12, "  " + "a" * 12 + "  "])
def test_accepted_names(name):
    assert ask(Bank(), "open", name) == {"ok": True}


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_names(name):
    assert ask(Bank(), "open", name) == refused("bad_name")


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["bob", " ann ", "", "a" * 13])
def test_lookup_of_unknown_account(bank, do, name):
    assert ask(bank, do, name, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, "5", None, [1]])
def test_bad_amounts(bank, do, amount):
    assert ask(bank, do, amount=amount) == refused("bad_amount")
    assert ask(bank, "balance") == balance_of(0)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(do):
    assert ask(Bank(), do, amount=0) == refused("bad_amount")


@pytest.mark.parametrize("do", ["erase", "", "OPEN", None, 1, ["open"]])
def test_unknown_command(bank, do):
    assert ask(bank, do, "", amount=0) == refused("unknown_command")


@pytest.fixture
def two_accounts(bank):
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=100)
    return bank


def assert_balances(bank, ann, bob):
    assert ask(bank, "balance") == balance_of(ann)
    assert ask(bank, "balance", "bob") == balance_of(bob)


def test_transfer_moves_money_and_answers_what_is_left(two_accounts):
    assert transfer(two_accounts, amount=30) == {"ok": True, "left": 70}
    assert_balances(two_accounts, 70, 30)
    assert transfer(two_accounts, amount=70) == {"ok": True, "left": 0}
    assert_balances(two_accounts, 0, 100)


@pytest.mark.parametrize(
    "source, target, amount, error",
    [
        ("ann", "bob", 101, "insufficient"),
        ("ann", "ann", 1, "same_account"),
        ("ann", "ann", 101, "same_account"),
        ("eve", "bob", 1, "unknown_account"),
        ("ann", "eve", 101, "unknown_account"),
        ("ann", " bob ", 1, "unknown_account"),
        ("eve", "eve", 1, "unknown_account"),
        ("eve", "eve", 0, "bad_amount"),
        ("ann", "ann", True, "bad_amount"),
    ],
)
def test_refused_transfer(two_accounts, source, target, amount, error):
    assert transfer(two_accounts, source, target, amount) == refused(error)
    assert_balances(two_accounts, 100, 0)


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "ann"}, {"ok": True}),
        ({"do": "deposit", "account": "ann", "amount": 5}, balance_of(5)),
        ({"do": "nope"}, refused("unknown_command")),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for command, expected in exchanges:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
