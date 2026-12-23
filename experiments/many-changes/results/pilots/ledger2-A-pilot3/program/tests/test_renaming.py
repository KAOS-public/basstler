import pytest

from helpers import pay, refused

OK = {"ok": True}


@pytest.fixture
def bank(ask):
    """A bank where Ann has 100 and Bob nothing."""
    ask("open", account="ann")
    ask("open", account="bob")
    ask("deposit", account="ann", amount=100)
    return ask


def rename(ask, account="ann", name="anna"):
    return ask("rename", account=account, name=name)


def balance(amount):
    return {"ok": True, "balance": amount}


def test_balance_and_history_go_to_the_new_name(bank):
    entries = bank("history", account="ann")
    assert rename(bank) == OK
    assert bank("balance", account="anna") == balance(100)
    assert bank("history", account="anna") == entries
    assert bank("balance", account="ann") == refused("unknown_account")
    assert bank("history", account="ann") == refused("unknown_account")


def test_lists_use_the_new_name_and_its_place(bank):
    rename(bank, name="zoe")
    assert bank("accounts")["accounts"] == [
        {"account": "bank", "balance": 0},
        {"account": "bob", "balance": 0},
        {"account": "zoe", "balance": 100},
    ]


def test_old_name_can_be_opened_as_a_new_account(bank):
    bank("set_limit", account="ann", limit=50)
    bank("set_daily_limit", account="ann", amount=30)
    bank("withdraw", account="ann", amount=30)
    bank("hold", account="ann", amount=10)
    bank("schedule", **{"from": "ann", "to": "bob", "amount": 1, "day": 2})
    bank("freeze", account="ann")
    rename(bank)
    assert bank("open", account="ann") == OK
    assert bank("balance", account="ann") == balance(0)
    assert bank("history", account="ann") == {"ok": True, "entries": []}
    assert bank("holds", account="ann") == {"ok": True, "holds": []}
    assert bank("available", account="ann") == {"ok": True, "available": 0}
    assert bank("set_limit", account="ann", limit=0) == {
        "ok": True,
        "before": 0,
    }
    assert bank("set_daily_limit", account="ann", amount=None) == {
        "ok": True,
        "before": None,
    }
    assert bank("payments")["payments"][0]["from"] == "anna"
    assert bank("deposit", account="ann", amount=1) == balance(1)
    assert bank("withdraw", account="ann", amount=1) == {
        "ok": True,
        "balance": 0,
        "left": 0,
    }


def test_limits_and_what_left_today_stay(bank):
    bank("set_limit", account="ann", limit=50)
    bank("set_daily_limit", account="ann", amount=30)
    bank("withdraw", account="ann", amount=20)
    rename(bank)
    assert bank("available", account="anna") == {"ok": True, "available": 130}
    over = refused("over_daily_limit")
    assert bank("withdraw", account="anna", amount=11) == over
    assert bank("withdraw", account="anna", amount=10) == {
        "ok": True,
        "balance": 70,
        "left": 120,
    }


def test_frozen_account_can_be_renamed_and_stays_frozen(bank):
    bank("freeze", account="ann")
    assert rename(bank) == OK
    assert bank("withdraw", account="anna", amount=1) == refused("frozen")


def test_holds_keep_their_numbers(bank):
    bank("hold", account="ann", amount=10)
    bank("hold", account="ann", amount=20)
    rename(bank)
    assert bank("holds", account="anna")["holds"] == [
        {"hold": 2, "amount": 20},
        {"hold": 1, "amount": 10},
    ]
    assert bank("capture", hold=1) == {"ok": True, "left": 70}
    assert bank("balance", account="anna") == balance(90)


def test_payments_from_and_to_the_account_use_the_new_name(bank):
    bank("schedule", **{"from": "ann", "to": "bob", "amount": 30, "day": 2})
    bank("schedule", **{"from": "bob", "to": "ann", "amount": 5, "day": 2})
    rename(bank)
    listed = bank("payments")["payments"]
    assert [(p["payment"], p["from"], p["to"]) for p in listed] == [
        (2, "bob", "anna"),
        (1, "anna", "bob"),
    ]
    assert bank("next_day") == {"ok": True, "day": 2, "failed": []}
    assert bank("balance", account="anna") == balance(75)


@pytest.mark.parametrize("name", ["ann", " ann ", "bob", "bank"])
def test_taken_name(bank, name):
    assert rename(bank, name=name) == refused("exists")


def test_name_of_a_closed_account_is_taken(bank):
    bank("close", account="bob")
    assert rename(bank, name="bob") == refused("exists")


@pytest.mark.parametrize("name", ["anna", "bank", "bob"])
def test_bank_cannot_be_renamed(bank, name):
    assert rename(bank, account="bank", name=name) == refused("reserved")


def test_unknown_and_closed_accounts(bank):
    assert rename(bank, account="cid", name="bob") == refused("unknown_account")
    bank("close", account="bob")
    assert rename(bank, account="bob") == refused("closed")


@pytest.mark.parametrize("account, name", [(" ", "anna"), ("cid", "x" * 13)])
def test_bad_names_come_first(bank, account, name):
    assert rename(bank, account, name) == refused("bad_name")


def test_names_are_stripped_and_case_counts(bank):
    assert rename(bank, " ann ", " Ann ") == OK
    assert bank("balance", account="Ann") == balance(100)


def test_is_listed_and_undone(bank):
    rename(bank)
    assert bank("audit")["commands"][-1] == "rename"
    assert bank("undo") == OK
    assert bank("balance", account="ann") == balance(100)
    assert bank("balance", account="anna") == refused("unknown_account")


def test_replays_commands_given_under_both_names(bank):
    rename(bank)
    bank("open", account="ann")
    pay(bank, 40, source="anna", target="ann")
    bank("deposit", account="ann", amount=1)
    bank("undo")
    assert bank("balance", account="ann") == balance(40)
    assert bank("balance", account="anna") == balance(60)


def test_refused_batch_takes_back_a_rename(bank):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "open", "account": "bob"},
    ]
    assert bank("batch", commands=commands) == {**refused("exists"), "at": 1}
    assert bank("balance", account="ann") == balance(100)
    assert bank("balance", account="anna") == refused("unknown_account")
