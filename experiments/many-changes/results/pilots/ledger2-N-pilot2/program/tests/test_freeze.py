import pytest
from helpers import OK, refused


@pytest.fixture
def frozen(run):
    """ann is frozen and holds 500; bob is not and holds 100."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    run("deposit", account="bob", amount=100)
    assert run("freeze", account="ann") == OK
    return run


def state(run):
    return [
        run(do, account=name)
        for do in ("balance", "history")
        for name in ("ann", "bob")
    ]


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann", "amount": 1}),
        ("withdraw", {"account": "ann", "amount": 501}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 501}),
    ],
)
def test_money_cannot_leave_a_frozen_account(frozen, do, fields):
    before = state(frozen)
    assert frozen(do, **fields) == refused("frozen")
    assert state(frozen) == before


@pytest.mark.parametrize(
    "source, target, amount, code",
    [
        ("ann", "ann", 1, "same_account"),
        ("ann", "eve", 1, "unknown_account"),
        ("eve", "ann", 1, "unknown_account"),
        ("ann", "bob", 0, "bad_amount"),
    ],
)
def test_earlier_errors_come_before_frozen(frozen, source, target, amount, code):
    reply = frozen("transfer", **{"from": source, "to": target, "amount": amount})
    assert reply == refused(code)


@pytest.mark.parametrize(
    "do, fields",
    [
        ("deposit", {"account": " ann ", "amount": 1}),
        ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
    ],
)
def test_money_can_reach_a_frozen_account(frozen, do, fields):
    assert frozen(do, **fields)["ok"]
    assert frozen("balance", account="ann")["balance"] == 501


def test_payment_reaches_a_frozen_account(frozen):
    frozen("schedule", **{"from": "bob", "to": "ann", "amount": 100, "day": 2})
    assert frozen("next_day")["failed"] == []
    assert frozen("balance", account="ann")["balance"] == 600


def test_everything_else_stays_possible(frozen):
    assert frozen("balance", account="ann") == {"ok": True, "balance": 500}
    assert len(frozen("history", account="ann")["entries"]) == 1
    assert frozen("open", account="ann") == refused("exists")
    assert frozen("withdraw", account="bob", amount=1)["ok"]


def test_unfreeze_allows_changes_again(frozen):
    # Freezing twice still needs only one unfreeze.
    assert frozen("freeze", account="ann") == OK
    assert frozen("unfreeze", account=" ann ") == OK
    assert frozen("unfreeze", account="ann") == OK
    reply = frozen("withdraw", account="ann", amount=500)
    assert reply == {"ok": True, "balance": 0, "left": 0}
    # Neither freezing nor a refusal is recorded or uses up a number.
    assert frozen("history", account="ann")["entries"][-1]["number"] == 3


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freeze_and_unfreeze_errors(run, do):
    assert run(do, account="eve") == refused("unknown_account")
    assert run(do, account=" ") == refused("bad_name")


def test_frozen_bank_stands_first_and_gets_money(frozen):
    frozen("freeze", account="bank")
    assert frozen("deposit", account="bank", amount=7)["ok"]
    assert frozen("accounts", first=1)["accounts"] == [
        {"account": "bank", "balance": 7}
    ]
