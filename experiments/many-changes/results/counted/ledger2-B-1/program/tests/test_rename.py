import pytest
from test_accounts import OK, refused
from test_accounts import command as cmd

from commands import answer
from journal import Journal


def run(*requests):
    journal = Journal()
    return [answer(journal, request) for request in requests]


def last(*requests):
    return run(*requests)[-1]


OPEN = cmd("open")
RENAME = cmd("rename", name="anna")
DEPOSIT = cmd("deposit", amount=100)
NEXT_DAY = {"do": "next_day"}
UNDO = {"do": "undo"}


def pay(source, target, amount=10):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": 2}


def test_rename_keeps_money_and_history():
    answers = run(
        OPEN,
        DEPOSIT,
        RENAME,
        cmd("balance", "anna"),
        cmd("history", "anna"),
        cmd("balance"),
    )
    assert answers[2] == OK
    assert answers[3] == {**OK, "balance": 100}
    assert [e["amount"] for e in answers[4]["entries"]] == [100]
    assert answers[5] == refused("unknown_account")


def test_old_name_opens_as_a_new_account():
    answers = run(
        OPEN,
        DEPOSIT,
        cmd("freeze"),
        cmd("set_limit", limit=5),
        cmd("set_daily_limit", amount=1),
        cmd("hold", amount=3),
        RENAME,
        OPEN,
        cmd("history"),
        cmd("holds"),
        cmd("available"),
        cmd("set_limit", limit=0),
        cmd("set_daily_limit", amount=None),
        cmd("deposit", amount=1),
        cmd("withdraw", amount=1),
    )
    assert answers[7:13] == [
        OK,
        {**OK, "entries": []},
        {**OK, "holds": []},
        {**OK, "available": 0},
        {**OK, "before": 0},
        {**OK, "before": None},
    ]
    assert answers[-1] == {**OK, "balance": 0, "left": 0}


def test_settings_and_holds_move_along():
    answers = run(
        OPEN,
        cmd("set_limit", limit=5),
        cmd("set_daily_limit", amount=4),
        cmd("hold", amount=3),
        cmd("freeze"),
        RENAME,
        cmd("available", "anna"),
        cmd("holds", "anna"),
        cmd("withdraw", "anna", amount=1),
        cmd("unfreeze", "anna"),
        cmd("set_limit", "anna", limit=5),
        cmd("set_daily_limit", "anna", amount=4),
        {"do": "capture", "hold": 1},
    )
    assert answers[6] == {**OK, "available": 2}
    assert answers[7] == {**OK, "holds": [{"hold": 1, "amount": 3}]}
    assert answers[8] == refused("frozen")
    assert answers[10] == {**OK, "before": 5}
    assert answers[11] == {**OK, "before": 4}
    assert answers[12] == {**OK, "left": 2}


def test_what_left_today_still_counts():
    answer_ = last(
        OPEN,
        DEPOSIT,
        cmd("set_daily_limit", amount=10),
        cmd("withdraw", amount=10),
        RENAME,
        cmd("withdraw", "anna", amount=1),
    )
    assert answer_ == refused("over_daily_limit")


def test_planned_payments_use_the_new_name():
    answers = run(
        OPEN,
        cmd("open", "bob"),
        DEPOSIT,
        cmd("deposit", "bob", amount=100),
        pay("ann", "bob"),
        pay("bob", "ann", 30),
        RENAME,
        OPEN,
        {"do": "payments"},
        NEXT_DAY,
        cmd("balance", "anna"),
        cmd("balance"),
    )
    listed = [(p["payment"], p["from"], p["to"]) for p in answers[8]["payments"]]
    assert listed == [(2, "bob", "anna"), (1, "anna", "bob")]
    assert answers[9] == {**OK, "day": 2, "failed": []}
    assert answers[10] == {**OK, "balance": 120}
    assert answers[11] == {**OK, "balance": 0}


def test_closing_after_rename_ends_the_plans():
    answer_ = last(
        OPEN,
        cmd("open", "bob"),
        pay("bob", "ann"),
        RENAME,
        cmd("close", "anna"),
        {"do": "payments"},
    )
    assert answer_ == {**OK, "payments": []}


def test_accounts_are_sorted_by_the_new_name():
    reply = last(OPEN, cmd("open", "bob"), cmd("rename", name="zoe"), {"do": "accounts"})
    assert [a["account"] for a in reply["accounts"]] == ["bank", "bob", "zoe"]


def test_new_name_is_trimmed():
    reply = last(OPEN, cmd("rename", name="  anna "), cmd("balance", "anna"))
    assert reply == {**OK, "balance": 0}


@pytest.mark.parametrize("name", ["", "   ", "x" * 13])
def test_bad_name_comes_before_unknown_account(name):
    assert last(cmd("rename", name=name)) == refused("bad_name")


@pytest.mark.parametrize(
    "setup, request_, code",
    [
        ([], cmd("rename", name="bank"), "unknown_account"),
        ([OPEN], cmd("rename", " ann", name="anna"), "unknown_account"),
        ([OPEN], cmd("rename", name="ann"), "exists"),
        ([OPEN], cmd("rename", name=" ann "), "exists"),
        ([OPEN], cmd("rename", name="bank"), "exists"),
        ([], cmd("rename", "bank", name="bank"), "exists"),
        ([], cmd("rename", "bank", name="money"), "reserved"),
        ([OPEN, cmd("close")], cmd("rename", name="anna"), "closed"),
        ([OPEN, cmd("close")], cmd("rename", name="ann"), "exists"),
        ([OPEN, cmd("open", "bob"), cmd("close", "bob")],
         cmd("rename", name="bob"), "exists"),
    ],
)
def test_refusals(setup, request_, code):
    assert last(*setup, request_) == refused(code)


def test_refused_rename_is_not_noted():
    reply = last(OPEN, cmd("rename", name="ann"), {"do": "audit"})
    assert reply == {**OK, "commands": ["open"]}


def test_undo_gives_the_old_name_back():
    answers = run(
        OPEN,
        DEPOSIT,
        RENAME,
        UNDO,
        cmd("balance"),
        cmd("balance", "anna"),
        {"do": "audit"},
    )
    assert answers[4] == {**OK, "balance": 100}
    assert answers[5] == refused("unknown_account")
    assert answers[6] == {**OK, "commands": ["open", "deposit"]}


def test_rename_in_a_batch():
    reply = last(
        OPEN,
        {"do": "batch", "commands": [RENAME, cmd("deposit", "anna", amount=2)]},
        cmd("balance", "anna"),
    )
    assert reply == {**OK, "balance": 2}


def test_refused_batch_keeps_the_old_name():
    reply = last(
        OPEN,
        {"do": "batch", "commands": [RENAME, cmd("balance")]},
        cmd("balance"),
    )
    assert reply == {**OK, "balance": 0}
