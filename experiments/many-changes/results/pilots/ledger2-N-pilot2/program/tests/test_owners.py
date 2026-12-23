import pytest
from helpers import OK, balance, refused, transfer

NOT_ALLOWED = refused("not_allowed")


@pytest.fixture
def owned(ann):
    """ann holds 500 and belongs to Ann Lee; hold 1 and payment 1 are on it."""
    ann("hold", account="ann", amount=50)
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 10, "day": 2})
    ann("set_owner", account="ann", owner="Ann Lee")
    return ann


GUARDED = [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("hold", {"account": "ann", "amount": 1}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 1, "day": 2}),
    ("cancel_payment", {"payment": 1}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 5}),
    ("set_daily_limit", {"account": "ann", "amount": 5}),
    ("set_minimum", {"account": "ann", "amount": 5}),
    ("set_owner", {"account": "ann", "owner": "Eve"}),
    ("set_owner", {"account": "ann", "owner": None}),
    ("rename", {"account": "ann", "name": "anna"}),
    ("close", {"account": "ann"}),
]


@pytest.mark.parametrize("do, fields", GUARDED)
@pytest.mark.parametrize("by", [{}, {"by": "Eve"}, {"by": "ann lee"}])
def test_only_the_owner_may(owned, do, fields, by):
    assert owned(do, **fields, **by) == NOT_ALLOWED
    assert balance(owned) == 500
    assert owned("audit")["commands"][-1] == "set_owner"


# `close` is left out: ann is not empty.
@pytest.mark.parametrize("do, fields", GUARDED[:-1])
def test_the_owner_may(owned, do, fields):
    assert owned(do, **fields, by=" Ann Lee ")["ok"]


def test_the_owner_may_close(run):
    run("open", account="ann")
    run("set_owner", account="ann", owner="Ann")
    assert run("close", account="ann", by="Ann") == OK


def test_set_owner_answers_before_and_null_removes(ann):
    assert ann("set_owner", account="ann", owner=" A ") == {**OK, "before": None}
    reply = ann("set_owner", account="ann", owner=None, by="A")
    assert reply == {**OK, "before": "A"}
    assert ann("withdraw", account="ann", amount=1)["ok"]


def test_putting_in_and_reading_need_no_permission(owned):
    assert owned("deposit", account="ann", amount=1)["ok"]
    owned("deposit", account="bob", amount=1)
    assert transfer(owned, "bob", "ann", 1)["ok"]
    for do in ("balance", "history", "holds", "available"):
        assert owned(do, account="ann")["ok"]
    assert owned("schedule", **{"from": "bob", "to": "ann", "amount": 1, "day": 2})["ok"]


def test_whole_program_commands_need_no_permission(owned):
    owned("set_owner", account="bank", owner="Boss")
    assert owned("set_fee", kind="transfer", rate=1000)["ok"]
    assert owned("interest", rate=100)["paid"] == 5
    assert owned("next_day")["failed"] == []
    assert balance(owned, "bob") == 10
    assert owned("undo") == OK
    assert owned("withdraw", account="bank", amount=1) == NOT_ALLOWED


def test_the_owner_moves_with_the_name(owned):
    owned("rename", account="ann", name="anna", by="Ann Lee")
    assert owned("withdraw", account="anna", amount=1) == NOT_ALLOWED
    owned("open", account="ann")
    assert owned("freeze", account="ann") == OK


def test_closed_comes_before_not_allowed(run):
    run("open", account="ann")
    run("set_owner", account="ann", owner="Ann")
    run("close", account="ann", by="Ann")
    assert run("freeze", account="ann") == refused("closed")


@pytest.mark.parametrize("do, fields", [GUARDED[0], GUARDED[4]])
def test_not_allowed_comes_before_later_errors(owned, do, fields):
    owned("freeze", account="ann", by="Ann Lee")
    assert owned(do, **fields) == NOT_ALLOWED
    huge = owned("hold", account="ann", amount=9999)
    assert huge == NOT_ALLOWED


@pytest.mark.parametrize("name", [" ", "x" * 13])
def test_bad_names(owned, name):
    bad = refused("bad_name")
    assert owned("set_owner", account="ann", owner=name) == bad
    assert owned("balance", account="ann", by=name) == bad
    assert owned("deposit", account="ann", amount=0, by=name) == bad
    assert owned("undo", by=name) == bad
    assert owned("batch", commands=[], by=name) == bad


def test_errors_before_bad_name(run):
    assert run("undo", by=" ") == refused("nothing_to_undo")
    assert run("dance", by=" ") == refused("unknown_command")
    assert run("set_fee", kind="x", rate=1, by=" ") == refused("unknown_command")
    commands = [{"do": "undo"}]
    assert run("batch", commands=commands, by=" ") == refused("bad_command")


def test_each_command_of_a_batch_carries_its_own_by(owned):
    withdraw = {"do": "withdraw", "account": "ann", "amount": 1}
    signed = {**withdraw, "by": "Ann Lee"}
    reply = owned("batch", commands=[signed, withdraw], by="Ann Lee")
    assert reply == {**NOT_ALLOWED, "at": 1}
    assert balance(owned) == 500
    assert owned("batch", commands=[signed, signed])["ok"]
    assert balance(owned) == 498


def test_undo_takes_back_the_owner(owned):
    assert owned("undo") == OK
    assert owned("withdraw", account="ann", amount=1)["ok"]
