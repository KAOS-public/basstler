import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bank import Bank  # noqa: E402

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def command(do, account="ann", **fields):
    return {"do": do, "account": account, **fields}


@pytest.fixture
def bank():
    bank = Bank()
    assert bank.handle(command("open")) == OK
    return bank


def balance(bank, account="ann"):
    return bank.handle(command("balance", account))


def test_new_account_is_empty(bank):
    assert balance(bank) == {"ok": True, "balance": 0}


def test_deposit_and_withdraw_answer_the_new_balance(bank):
    assert bank.handle(command("deposit", amount=500)) == {"ok": True, "balance": 500}
    assert bank.handle(command("withdraw", amount=200)) == {
        "ok": True,
        "balance": 300,
        "left": 300,
    }
    assert bank.handle(command("withdraw", amount=300)) == {
        "ok": True,
        "balance": 0,
        "left": 0,
    }


def test_balance_cannot_go_below_zero(bank):
    assert bank.handle(command("withdraw", amount=1)) == refused("insufficient")
    assert balance(bank) == {"ok": True, "balance": 0}


def test_name_in_use(bank):
    assert bank.handle(command("open")) == refused("exists")
    assert bank.handle(command("open", " ann ")) == refused("exists")


def test_blanks_around_a_new_name_are_dropped(bank):
    assert bank.handle(command("open", "  bob ")) == OK
    assert balance(bank, "bob") == {"ok": True, "balance": 0}


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_name(bank, name):
    assert bank.handle(command("open", name)) == refused("bad_name")


@pytest.mark.parametrize("name", ["a", "a" * 12, " " + "a" * 12 + " "])
def test_name_length_limits(bank, name):
    assert bank.handle(command("open", name)) == OK


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, "5", None])
def test_bad_amount(bank, do, amount):
    assert bank.handle(command(do, amount=amount)) == refused("bad_amount")
    assert balance(bank) == {"ok": True, "balance": 0}


@pytest.mark.parametrize("name", ["bob", "", "a" * 13, " ann "])
@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
def test_lookup_of_a_missing_account(bank, do, name):
    assert bank.handle(command(do, name, amount=1)) == refused("unknown_account")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(bank, do):
    assert bank.handle(command(do, "bob", amount=0)) == refused("bad_amount")


@pytest.mark.parametrize("do", ["delete", "", None, ["open"], {}])
def test_unknown_command_comes_first(bank, do):
    assert bank.handle(command(do, "", amount=0)) == refused("unknown_command")


def test_program_answers_each_line_before_reading_the_next():
    steps = [
        (command("open"), OK),
        (command("deposit", amount=5), {"ok": True, "balance": 5}),
        (command("fly"), refused("unknown_command")),
    ]
    with subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for sent, expected in steps:
            process.stdin.write(json.dumps(sent) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
    assert process.returncode == 0
