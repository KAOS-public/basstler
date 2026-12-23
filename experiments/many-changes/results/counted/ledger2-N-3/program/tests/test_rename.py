import pytest

from test_accounts import ask, refused, transfer

from bank import Bank

OK = {"ok": True}


def rename(bank, account="ann", name="anna"):
    return bank.answer({"do": "rename", "account": account, "name": name})


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=500)
    return bank


def test_balance_and_history_move_to_the_new_name(bank):
    entries = ask(bank, "history")
    assert rename(bank) == OK
    assert ask(bank, "balance", "anna") == {"ok": True, "balance": 500}
    assert ask(bank, "history", "anna") == entries
    assert ask(bank, "balance") == refused("unknown_account")
    assert ask(bank, "history") == refused("unknown_account")


def test_list_of_accounts_uses_and_sorts_by_the_new_name(bank):
    rename(bank, name="zed")
    names = [entry["account"] for entry in ask(bank, "accounts")["accounts"]]
    assert names == ["bank", "bob", "zed"]


def test_credit_limit_and_frozen_move(bank):
    ask(bank, "set_limit", limit=100)
    ask(bank, "freeze")
    rename(bank)
    assert ask(bank, "available", "anna") == {"ok": True, "available": 600}
    assert ask(bank, "withdraw", "anna", amount=1) == refused("frozen")


def test_daily_limit_and_what_left_today_move(bank):
    ask(bank, "set_daily_limit", amount=100)
    ask(bank, "withdraw", amount=60)
    rename(bank)
    assert ask(bank, "withdraw", "anna", amount=41) == refused("over_daily_limit")
    assert ask(bank, "withdraw", "anna", amount=40)["ok"]


def test_holds_move(bank):
    ask(bank, "hold", amount=100)
    ask(bank, "hold", amount=200)
    holds = ask(bank, "holds")
    rename(bank)
    assert ask(bank, "holds", "anna") == holds
    assert ask(bank, "capture", hold=1) == {"ok": True, "left": 200}
    assert ask(bank, "balance", "anna") == {"ok": True, "balance": 400}


def test_payments_on_either_side_use_the_new_name(bank):
    for source, target in (("ann", "bob"), ("bob", "ann")):
        command = {"do": "schedule", "from": source, "to": target}
        assert bank.answer({**command, "amount": 10, "day": 2})["ok"]
    rename(bank)
    payments = ask(bank, "payments")["payments"]
    assert [(p["payment"], p["from"], p["to"]) for p in payments] == [
        (2, "bob", "anna"),
        (1, "anna", "bob"),
    ]
    assert ask(bank, "next_day")["failed"] == []
    assert ask(bank, "balance", "anna") == {"ok": True, "balance": 500}


def test_old_name_opens_a_new_account(bank):
    ask(bank, "set_limit", limit=100)
    ask(bank, "set_daily_limit", amount=1)
    ask(bank, "freeze")
    ask(bank, "hold", amount=5)
    rename(bank)
    assert ask(bank, "open") == OK
    assert ask(bank, "history") == {"ok": True, "entries": []}
    assert ask(bank, "holds") == {"ok": True, "holds": []}
    assert ask(bank, "available") == {"ok": True, "available": 0}
    ask(bank, "deposit", amount=50)
    assert transfer(bank, "ann", "bob", 50)["ok"]


def test_new_name_is_trimmed(bank):
    assert rename(bank, name="  anna ") == OK
    assert ask(bank, "balance", "anna")["ok"]


@pytest.mark.parametrize(
    "account, name, error",
    [
        ("eve", " ", "bad_name"),
        ("ann", "x" * 13, "bad_name"),
        ("eve", "bob", "unknown_account"),
        ("ann", "ann", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bob", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "bob", "exists"),
        ("bank", "bank", "exists"),
        ("bank", "vault", "reserved"),
    ],
)
def test_refused_rename(bank, account, name, error):
    assert rename(bank, account, name) == refused(error)
    assert ask(bank, "audit")["commands"] == ["open", "open", "deposit"]


def test_closed_account(bank):
    ask(bank, "close", "bob")
    assert rename(bank, "bob", "rob") == refused("closed")
    assert rename(bank, "bob", "ann") == refused("exists")
    assert rename(bank, "ann", "bob") == refused("exists")


def test_refused_batch_takes_back_a_rename(bank):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "withdraw", "account": "anna", "amount": 501},
    ]
    answer = bank.answer({"do": "batch", "commands": commands})
    assert answer == {"ok": False, "error": "insufficient", "at": 1}
    assert ask(bank, "balance")["ok"]
    assert ask(bank, "balance", "anna") == refused("unknown_account")
