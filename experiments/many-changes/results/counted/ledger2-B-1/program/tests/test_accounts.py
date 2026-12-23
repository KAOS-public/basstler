import json
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def command(do, account="ann", **fields):
    return {"do": do, "account": account, **fields}


def send(lines):
    """Run the program on this input and return the lines it answers."""
    done = subprocess.run(
        [sys.executable, str(MAIN)],
        input=lines,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return done.stdout.splitlines()


def run(*commands):
    lines = "".join(json.dumps(each) + "\n" for each in commands)
    return [json.loads(line) for line in send(lines)]


def last(*commands):
    return run(*commands)[-1]


def test_open_starts_at_zero():
    assert run(command("open"), command("balance")) == [OK, {**OK, "balance": 0}]


def test_deposit_and_withdraw_answer_new_balance():
    answers = run(
        command("open"),
        command("deposit", amount=500),
        command("withdraw", amount=200),
        command("withdraw", amount=300),
        command("balance"),
    )
    assert [each.get("balance") for each in answers] == [None, 500, 300, 0, 0]


def test_accounts_are_separate():
    answer = last(
        command("open"),
        command("open", "bob"),
        command("deposit", amount=5),
        command("balance", "bob"),
    )
    assert answer == {**OK, "balance": 0}


def test_open_name_in_use():
    assert last(command("open"), command("open", " ann ")) == refused("exists")


def test_refused_commands_change_nothing():
    answers = run(
        command("open"),
        command("deposit", amount=5),
        command("open"),
        command("withdraw", amount=6),
        command("deposit", amount=-1),
        command("balance"),
    )
    assert answers[2:] == [
        refused("exists"),
        refused("insufficient"),
        refused("bad_amount"),
        {**OK, "balance": 5},
    ]


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, False, "5", None, [1]])
def test_bad_amount(do, amount):
    assert last(command("open"), command(do, amount=amount)) == refused("bad_amount")


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance", "history"])
@pytest.mark.parametrize("account", ["bob", "", "   ", "x" * 13, " ann "])
def test_lookup_of_missing_account(do, account):
    answer = last(command("open"), command(do, account, amount=1))
    assert answer == refused("unknown_account")


@pytest.mark.parametrize("name", ["", "  \t ", "x" * 13])
def test_bad_name(name):
    assert run(command("open", name)) == [refused("bad_name")]


@pytest.mark.parametrize("name", ["a", "x" * 12, "  " + "x" * 12 + "  ", "é" * 12])
def test_name_is_trimmed_then_measured(name):
    answers = run(command("open", name), command("balance", name.strip()))
    assert answers == [OK, {**OK, "balance": 0}]


@pytest.mark.parametrize("do", ["shut", "", "OPEN", None, 3, ["open"]])
def test_unknown_command_comes_first(do):
    answer = run({"do": do, "account": "", "amount": 0})
    assert answer == [refused("unknown_command")]


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(do):
    assert run(command(do, amount=0)) == [refused("bad_amount")]


def test_unknown_account_comes_before_insufficient():
    assert run(command("withdraw", amount=1)) == [refused("unknown_account")]


def test_each_answer_arrives_before_the_next_command():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for do, expected in [("open", OK), ("balance", {**OK, "balance": 0})]:
            process.stdin.write(json.dumps(command(do)) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()


def test_money_has_no_upper_limit():
    # Written as text: this process has Python's limit on long integers.
    big = "9" * 5000
    lines = json.dumps(command("open")) + "\n"
    lines += '{"do": "deposit", "account": "ann", "amount": %s}\n' % big
    lines += json.dumps(command("deposit", amount=1)) + "\n"
    assert send(lines)[-1] == '{"ok": true, "balance": 1%s}' % ("0" * 5000)
