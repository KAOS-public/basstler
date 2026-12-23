import pytest
from helpers import OK, refused, transfer


def rename(run, account="ann", name="anna"):
    return run("rename", account=account, name=name)


def test_the_account_keeps_balance_and_history(ann):
    before = ann("history", account="ann")
    assert rename(ann) == OK
    assert ann("balance", account="anna") == {"ok": True, "balance": 500}
    assert ann("history", account="anna") == before
    assert ann("balance", account="ann") == refused("unknown_account")


def test_lists_use_and_sort_by_the_new_name(ann):
    rename(ann, name="zoe")
    names = [a["account"] for a in ann("accounts")["accounts"]]
    assert names == ["bank", "bob", "zoe"]


def test_freeze_and_credit_limit_move_along(ann):
    ann("set_limit", account="ann", limit=50)
    ann("freeze", account="ann")
    rename(ann)
    assert ann("withdraw", account="anna", amount=1) == refused("frozen")
    assert ann("available", account="anna")["available"] == 550


def test_daily_limit_and_what_left_today_move_along(ann):
    ann("set_daily_limit", account="ann", amount=100)
    ann("withdraw", account="ann", amount=60)
    rename(ann)
    reply = ann("withdraw", account="anna", amount=41)
    assert reply == refused("over_daily_limit")
    assert ann("withdraw", account="anna", amount=40)["ok"]


def test_holds_move_along_with_their_numbers(ann):
    ann("hold", account="ann", amount=10)
    ann("hold", account="ann", amount=20)
    rename(ann)
    assert ann("holds", account="anna")["holds"] == [
        {"hold": 2, "amount": 20},
        {"hold": 1, "amount": 10},
    ]
    assert ann("capture", hold=1) == {"ok": True, "left": 470}


def test_payments_from_and_to_the_account_use_the_new_name(ann):
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 30, "day": 2})
    ann("schedule", **{"from": "bob", "to": "ann", "amount": 10, "day": 2})
    rename(ann)
    listed = ann("payments")["payments"]
    assert [(p["payment"], p["from"], p["to"]) for p in listed] == [
        (2, "bob", "anna"),
        (1, "anna", "bob"),
    ]
    assert ann("next_day")["failed"] == []
    assert ann("balance", account="anna")["balance"] == 480


def test_the_old_name_is_like_new(ann):
    ann("set_limit", account="ann", limit=50)
    ann("set_daily_limit", account="ann", amount=0)
    ann("freeze", account="ann")
    ann("hold", account="ann", amount=10)
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 1, "day": 2})
    rename(ann)
    assert ann("open", account="ann") == OK
    assert ann("history", account="ann")["entries"] == []
    assert ann("holds", account="ann")["holds"] == []
    assert ann("available", account="ann")["available"] == 0
    assert ann("set_daily_limit", account="ann", amount=None)["before"] is None
    assert ann("deposit", account="ann", amount=5)["ok"]
    assert transfer(ann, "ann", "bob", 5)["ok"]
    ann("close", account="ann")
    assert ann("payments")["payments"][0]["from"] == "anna"


@pytest.mark.parametrize(
    "account, name, code",
    [
        ("ann", " ", "bad_name"),
        ("eve", "x" * 13, "bad_name"),
        ("eve", "bob", "unknown_account"),
        ("ann", "bob", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "bank", "exists"),
        ("bank", "vault", "reserved"),
    ],
)
def test_refusals(ann, account, name, code):
    assert rename(ann, account, name) == refused(code)


def test_closed_accounts(run):
    run("open", account="ann")
    run("open", account="bob")
    run("close", account="ann")
    assert rename(run) == refused("closed")
    assert rename(run, "ann", "bob") == refused("exists")
    assert rename(run, "bob", "ann") == refused("exists")


def test_blanks_are_dropped(ann):
    assert rename(ann, " ann ", " anna ") == OK
    assert ann("balance", account="anna")["ok"]


def test_audited_and_undone(ann):
    rename(ann)
    assert ann("audit")["commands"][-1] == "rename"
    assert ann("undo") == OK
    assert ann("balance", account="ann")["balance"] == 500
    assert ann("balance", account="anna") == refused("unknown_account")


def test_a_refused_batch_takes_the_renaming_back(ann):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "balance", "account": "ann"},
    ]
    assert ann("batch", commands=commands)["at"] == 1
    assert ann("balance", account="ann")["ok"]
