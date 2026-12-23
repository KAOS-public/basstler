import pytest

from helpers import ask, ok


def rename(bank, account="ann", name="anna"):
    return ask(bank, "rename", account=account, name=name)


def refused(code):
    return {"ok": False, "error": code}


def test_balance_and_history_go_with_the_account(bank):
    history = ok(bank, "history", account="ann")
    assert rename(bank) == {"ok": True}
    assert ok(bank, "balance", account="anna") == {"balance": 500}
    assert ok(bank, "history", account="anna") == history
    assert ask(bank, "balance", account="ann") == refused("unknown_account")
    assert [row["account"] for row in ok(bank, "accounts")["accounts"]] == [
        "bank",
        "anna",
        "bob",
    ]


def test_name_is_stripped(bank):
    assert rename(bank, name="  anna ") == {"ok": True}
    assert ok(bank, "balance", account="anna") == {"balance": 500}


@pytest.mark.parametrize("name", ["Ann", "ANN"])
def test_case_alone_makes_a_new_name(bank, name):
    assert rename(bank, name=name) == {"ok": True}
    assert ok(bank, "balance", account=name) == {"balance": 500}


def test_credit_limit_holds_and_freezing_go_with_the_account(bank):
    ok(bank, "set_limit", account="ann", limit=100)
    ok(bank, "hold", account="ann", amount=50)
    ok(bank, "freeze", account="ann")
    rename(bank)
    assert ok(bank, "holds", account="anna") == {"holds": [{"hold": 1, "amount": 50}]}
    assert ok(bank, "available", account="anna") == {"available": 550}
    assert ask(bank, "capture", hold=1) == refused("frozen")
    ok(bank, "unfreeze", account="anna")
    assert ok(bank, "capture", hold=1) == {"left": 550}


def test_daily_limit_and_what_has_left_go_with_the_account(bank):
    ok(bank, "set_daily_limit", account="ann", amount=100)
    ok(bank, "withdraw", account="ann", amount=60)
    rename(bank)
    reply = ask(bank, "withdraw", account="anna", amount=41)
    assert reply == refused("over_daily_limit")
    assert ok(bank, "set_daily_limit", account="anna", amount=None) == {"before": 100}


def test_planned_payments_use_the_new_name_on_both_sides(bank):
    ok(bank, "schedule", **{"from": "ann", "to": "bob", "amount": 10, "day": 2})
    ok(bank, "schedule", **{"from": "bob", "to": "ann", "amount": 5, "day": 2})
    rename(bank)
    assert ok(bank, "payments")["payments"] == [
        {"payment": 2, "from": "bob", "to": "anna", "amount": 5, "day": 2},
        {"payment": 1, "from": "anna", "to": "bob", "amount": 10, "day": 2},
    ]
    assert ok(bank, "next_day") == {"day": 2, "failed": []}
    assert ok(bank, "balance", account="anna") == {"balance": 495}


def test_old_name_opens_a_fresh_account(bank):
    ok(bank, "set_limit", account="ann", limit=100)
    ok(bank, "set_daily_limit", account="ann", amount=100)
    ok(bank, "withdraw", account="ann", amount=60)
    ok(bank, "hold", account="ann", amount=5)
    ok(bank, "freeze", account="ann")
    rename(bank)
    ok(bank, "open", account="ann")
    assert ok(bank, "history", account="ann") == {"entries": []}
    assert ok(bank, "holds", account="ann") == {"holds": []}
    assert ok(bank, "available", account="ann") == {"available": 0}
    assert ok(bank, "set_daily_limit", account="ann", amount=10) == {"before": None}
    ok(bank, "deposit", account="ann", amount=10)
    assert ok(bank, "withdraw", account="ann", amount=10)["balance"] == 0


@pytest.mark.parametrize(
    "account, name, code",
    [
        ("ann", " ", "bad_name"),
        ("eve", "a" * 13, "bad_name"),
        ("eve", "bob", "unknown_account"),
        ("ann", "ann", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bob", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "bank", "exists"),
        ("bank", "bob", "exists"),
        ("bank", "vault", "reserved"),
    ],
)
def test_refusals(bank, account, name, code):
    assert rename(bank, account, name) == refused(code)
    assert ok(bank, "audit")["commands"] == ["open", "open", "deposit"]


def test_closed_accounts(bank):
    ok(bank, "close", account="bob")
    assert rename(bank, "bob", "rob") == refused("closed")
    assert rename(bank, "bob", "ann") == refused("exists")
    assert rename(bank, "ann", "bob") == refused("exists")


def test_refused_batch_takes_the_renaming_back(bank):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "deposit", "account": "ann", "amount": 1},
    ]
    reply = ask(bank, "batch", commands=commands)
    assert reply == {"ok": False, "error": "unknown_account", "at": 1}
    assert ok(bank, "balance", account="ann") == {"balance": 500}


def test_undo(bank):
    rename(bank)
    ok(bank, "undo")
    assert ok(bank, "balance", account="ann") == {"balance": 500}
    assert ask(bank, "balance", account="anna") == refused("unknown_account")
