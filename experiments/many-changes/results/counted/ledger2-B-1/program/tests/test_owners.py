"""Owners of accounts, and what only an owner may do."""

import pytest

from commands import answer
from journal import Journal

OWNER = "Ann Lee"


def run(journal, do, **fields):
    return answer(journal, {"do": do, **fields})


def refused(code):
    """The whole answer to a command refused by itself."""
    return dict(ok=False, error=code)


@pytest.fixture
def journal():
    """`ann` is owned and has 100, a hold (1) and a payment (1); `bob` is free."""
    journal = Journal()
    run(journal, "open", account="ann")
    run(journal, "open", account="bob")
    run(journal, "deposit", account="ann", amount=100)
    run(journal, "deposit", account="bob", amount=100)
    run(journal, "hold", account="ann", amount=10)
    run(journal, "schedule", **{"from": "ann", "to": "bob"}, amount=5, day=2)
    run(journal, "set_owner", account="ann", owner=OWNER)
    return journal


GUARDED = [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 1, "day": 3}),
    ("cancel_payment", {"payment": 1}),
    ("hold", {"account": "ann", "amount": 1}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 1}),
    ("set_daily_limit", {"account": "ann", "amount": 1}),
    ("set_owner", {"account": "ann", "owner": None}),
    ("rename", {"account": "ann", "name": "amy"}),
]


@pytest.mark.parametrize("do, fields", GUARDED)
@pytest.mark.parametrize("by", [{}, {"by": "Bob"}, {"by": "ann lee"}, {"by": None}])
def test_only_the_owner_may_change(journal, do, fields, by):
    assert run(journal, do, **fields, **by) == refused("not_allowed")


@pytest.mark.parametrize("do, fields", GUARDED)
def test_the_owner_may_change(journal, do, fields):
    assert run(journal, do, **fields, by=OWNER)["ok"]


def test_close_needs_the_owner_before_not_empty(journal):
    assert run(journal, "close", account="ann") == refused("not_allowed")
    assert run(journal, "close", account="ann", by=OWNER) == refused("not_empty")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("deposit", {"account": "ann", "amount": 1}),
        ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
        ("schedule", {"from": "bob", "to": "ann", "amount": 1, "day": 3}),
        ("balance", {"account": "ann"}),
        ("history", {"account": "ann"}),
        ("holds", {"account": "ann"}),
        ("available", {"account": "ann"}),
        ("payments", {}),
        ("accounts", {}),
        ("set_fee", {"kind": "transfer", "rate": 1}),
        ("interest", {"rate": 1}),
        ("undo", {}),
    ],
)
def test_needs_no_permission(journal, do, fields):
    assert run(journal, do, **fields)["ok"]


def test_planned_payments_run_without_permission(journal):
    assert run(journal, "next_day") == {"ok": True, "day": 2, "failed": []}
    assert run(journal, "balance", account="bob")["balance"] == 105


def test_set_owner_answers_before_and_trims(journal):
    reply = run(journal, "set_owner", account="ann", owner="  Cy ", by=OWNER)
    assert reply == {"ok": True, "before": OWNER}
    reply = run(journal, "set_owner", account="ann", owner=None, by="Cy")
    assert reply == {"ok": True, "before": "Cy"}
    assert run(journal, "withdraw", account="ann", amount=1)["ok"]
    reply = run(journal, "set_owner", account="ann", owner="Di")
    assert reply == {"ok": True, "before": None}


@pytest.mark.parametrize("owner", ["   ", "x" * 13])
def test_bad_owner_name(journal, owner):
    reply = run(journal, "set_owner", account="zed", owner=owner)
    assert reply == refused("bad_name")


def test_closed_comes_before_not_allowed(journal):
    run(journal, "open", account="cy")
    run(journal, "set_owner", account="cy", owner="Cy")
    run(journal, "close", account="cy", by="Cy")
    assert run(journal, "freeze", account="cy") == refused("closed")


def test_not_allowed_comes_before_frozen_and_insufficient(journal):
    assert run(journal, "withdraw", account="ann", amount=999) == refused("not_allowed")
    run(journal, "freeze", account="ann", by=OWNER)
    assert run(journal, "withdraw", account="ann", amount=1) == refused("not_allowed")


RESERVED_FOR_BANK = [
    ("close", {}),
    ("rename", {"name": "vault"}),
    ("set_daily_limit", {"amount": 1}),
]


@pytest.mark.parametrize("do, fields", RESERVED_FOR_BANK)
def test_reserved_comes_before_not_allowed(journal, do, fields):
    run(journal, "set_owner", account="bank", owner="Cy")
    assert run(journal, do, account="bank", **fields) == refused("reserved")


def test_owned_bank(journal):
    run(journal, "set_owner", account="bank", owner="Cy")
    assert run(journal, "withdraw", account="bank", amount=1) == refused("not_allowed")
    assert run(journal, "withdraw", account="bank", amount=1, by="Cy")["ok"]


def test_owner_stays_after_rename(journal):
    run(journal, "rename", account="ann", name="amy", by=OWNER)
    assert run(journal, "freeze", account="amy") == refused("not_allowed")
    run(journal, "open", account="ann")
    assert run(journal, "freeze", account="ann")["ok"]


def test_each_command_of_a_batch_carries_its_own_by(journal):
    step = {"do": "withdraw", "account": "ann", "amount": 1}
    reply = run(journal, "batch", commands=[{**step, "by": OWNER}, step], by=OWNER)
    assert reply == {"ok": False, "error": "not_allowed", "at": 1}
    assert run(journal, "balance", account="ann")["balance"] == 100


def test_undo_takes_back_the_owner(journal):
    run(journal, "undo")
    assert run(journal, "withdraw", account="ann", amount=1)["ok"]


@pytest.mark.parametrize(
    "do, number, code",
    [
        ("release", "hold", "unknown_hold"),
        ("capture", "hold", "unknown_hold"),
        ("cancel_payment", "payment", "unknown_payment"),
    ],
)
def test_unknown_number_comes_before_not_allowed(journal, do, number, code):
    assert run(journal, do, **{number: 9}) == refused(code)


def test_not_allowed_comes_before_over_daily_limit(journal):
    run(journal, "set_daily_limit", account="ann", amount=0, by=OWNER)
    assert run(journal, "capture", hold=1) == refused("not_allowed")
