import pytest

from tests.answers import ok, refused


def rename(send, account="ann", name="anna"):
    return send("rename", account=account, name=name)


@pytest.fixture
def ann(send):
    """A bank with the accounts ann, holding 100, and bob."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)
    return send


def test_balance_and_history_move_to_the_new_name(ann):
    entries = ann("history", account="ann")
    assert rename(ann) == ok()
    assert ann("balance", account="anna") == ok(balance=100)
    assert ann("history", account="anna") == entries
    assert ann("accounts")["accounts"][1] == {"account": "anna", "balance": 100}
    assert ann("balance", account="ann") == refused("unknown_account")


def test_the_new_name_is_trimmed(ann):
    assert rename(ann, name="  anna ") == ok()
    assert ann("balance", account="anna") == ok(balance=100)


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_name_comes_first(send, name):
    assert rename(send, account="eve", name=name) == refused("bad_name")


@pytest.mark.parametrize("account, name, error", [
    ("eve", "bob", "unknown_account"),
    (" ann ", "anna", "unknown_account"),
    ("ann", "bob", "exists"),
    ("ann", " ann ", "exists"),
    ("ann", "bank", "exists"),
    ("bank", "bank", "exists"),
    ("bank", "bob", "exists"),
    ("bank", "vault", "reserved"),
])
def test_refusals(ann, account, name, error):
    assert rename(ann, account, name) == refused(error)
    assert ann("balance", account="ann") == ok(balance=100)
    assert ann("audit")["commands"] == ["open", "open", "deposit"]


def test_only_the_case_can_change(ann):
    assert rename(ann, name="Ann") == ok()
    assert ann("balance", account="Ann") == ok(balance=100)


def test_closed_accounts(ann):
    ann("close", account="bob")
    assert rename(ann, "bob", "bert") == refused("closed")
    assert rename(ann, "ann", "bob") == refused("exists")
    assert rename(ann, "bob", "ann") == refused("exists")


def test_frozen_and_credit_limit_stay(ann):
    ann("set_limit", account="ann", limit=50)
    ann("freeze", account="ann")
    assert rename(ann) == ok()
    assert ann("withdraw", account="anna", amount=1) == refused("frozen")
    assert ann("available", account="anna") == ok(available=150)
    assert ann("set_limit", account="anna", limit=0) == ok(before=50)


def test_holds_stay_with_their_numbers(ann):
    ann("hold", account="ann", amount=30)
    rename(ann)
    assert ann("holds", account="anna") == ok(holds=[{"hold": 1, "amount": 30}])
    assert ann("available", account="anna") == ok(available=70)
    assert ann("capture", hold=1) == ok(left=70)
    assert ann("balance", account="anna") == ok(balance=70)


def test_daily_limit_and_what_has_left_today_stay(ann):
    ann("set_daily_limit", account="ann", amount=10)
    ann("withdraw", account="ann", amount=8)
    rename(ann)
    assert ann("withdraw", account="anna", amount=3) == refused("over_daily_limit")
    assert ann("set_daily_limit", account="anna", amount=10) == ok(before=10)


def test_planned_payments_use_the_new_name(ann):
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 10, "day": 2})
    ann("schedule", **{"from": "bob", "to": "ann", "amount": 4, "day": 2})
    rename(ann)
    listed = ann("payments")["payments"]
    assert [(each["from"], each["to"]) for each in listed] == [("bob", "anna"), ("anna", "bob")]
    assert ann("next_day") == ok(day=2, failed=[])
    assert ann("balance", account="anna") == ok(balance=94)


def test_closing_after_renaming_ends_the_payments(send):
    send("open", account="ann")
    send("schedule", **{"from": "bank", "to": "ann", "amount": 1, "day": 2})
    rename(send)
    send("close", account="anna")
    assert send("payments") == ok(payments=[])


def test_the_old_name_is_a_new_account(ann):
    ann("set_limit", account="ann", limit=50)
    ann("set_daily_limit", account="ann", amount=0)
    ann("freeze", account="ann")
    ann("hold", account="ann", amount=5)
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 1, "day": 2})
    rename(ann)
    assert ann("open", account="ann") == ok()
    assert ann("history", account="ann") == ok(entries=[])
    assert ann("holds", account="ann") == ok(holds=[])
    assert ann("available", account="ann") == ok(available=0)
    assert ann("set_daily_limit", account="ann", amount=None) == ok(before=None)
    assert ann("deposit", account="ann", amount=2) == ok(balance=2)
    assert ann("withdraw", account="ann", amount=1) == ok(balance=1, left=1)
    assert ann("payments")["payments"][0]["from"] == "anna"


def test_audit_and_undo(ann):
    rename(ann)
    assert ann("audit")["commands"][-1] == "rename"
    assert ann("undo") == ok()
    assert ann("balance", account="ann") == ok(balance=100)
    assert ann("balance", account="anna") == refused("unknown_account")


def test_refused_batch_takes_the_renaming_back(ann):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "balance", "account": "ann"},
    ]
    assert ann("batch", commands=commands) == {**refused("unknown_account"), "at": 1}
    assert ann("balance", account="ann") == ok(balance=100)
