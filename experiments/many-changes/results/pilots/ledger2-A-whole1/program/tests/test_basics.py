"""Accounts, transfers, history, freezing, limits, audit."""
import json
import subprocess
import sys
import pathlib

import pytest

MAIN = pathlib.Path(__file__).resolve().parent.parent / "main.py"


def test_program_answers_line_by_line():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for do in ("open", "balance"):
            process.stdin.write(json.dumps({"do": do, "account": "a"}) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline())["ok"] is True
        process.stdin.close()


def test_open_deposit_withdraw(bank):
    assert bank("open", account=" ann ") == {"ok": True}
    assert bank("deposit", account="ann", amount=500)["balance"] == 500
    assert bank("withdraw", account="ann", amount=200) == {
        "ok": True, "balance": 300, "left": 300}
    assert bank.refused("open", account="ann") == "exists"
    assert bank.refused("withdraw", account="ann", amount=301) == (
        "insufficient")


@pytest.mark.parametrize("amount", [True, 0, -1, 1.5, "1", None])
def test_bad_amount(bank, amount):
    assert bank.refused("deposit", account="x", amount=amount) == "bad_amount"


def test_error_order(bank):
    assert bank.refused("nope", account="") == "unknown_command"
    assert bank.refused("deposit", account=" ", amount=0) == "bad_name"
    assert bank.refused("deposit", account="a" * 13, amount=1) == "bad_name"
    assert bank.refused("balance", account="a", by="") == "bad_name"
    assert bank.refused("deposit", account="x", amount=1) == "unknown_account"


def test_transfer(two):
    assert two("transfer", **{"from": "ann", "to": "bob"}, amount=100) == {
        "ok": True, "left": 900}
    assert two.refused("transfer", **{"from": "ann", "to": "ann "},
                       amount=1) == "same_account"


def test_history_numbers_and_first(two):
    two("transfer", **{"from": "ann", "to": "bob"}, amount=100)
    assert two("history", account="bob")["entries"] == [
        {"number": 3, "kind": "transfer", "amount": 100, "balance": 100,
         "day": 1}]
    assert len(two("history", account="ann", first=1)["entries"]) == 1
    assert two.refused("history", account="zed", first=0) == "bad_amount"


def test_freezing(two):
    two("freeze", account="ann")
    assert two("freeze", account="ann") == {"ok": True}
    assert two.refused("withdraw", account="ann", amount=5000) == "frozen"
    assert two("deposit", account="ann", amount=1)["ok"]
    two("unfreeze", account="ann")
    assert two("withdraw", account="ann", amount=1)["ok"]


def test_credit_limit(two):
    assert two("set_limit", account="bob", limit=300)["before"] == 0
    assert two("withdraw", account="bob", amount=300)["left"] == 0
    assert two.refused("set_limit", account="bob", limit=299) == (
        "insufficient")
    assert two.refused("set_limit", account="bob", limit=-1) == "bad_amount"


def test_audit_lists_accepted_changes(two):
    two("balance", account="ann")
    two.refused("open", account="ann")
    assert two("audit")["commands"] == ["open", "deposit", "open"]
    assert two("audit", first=2)["commands"] == ["open", "deposit"]
