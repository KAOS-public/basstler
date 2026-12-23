import pytest

from bank import Bank
from test_bank import accepted, refused, run, transfer
from test_undo import undo

OWNER = "Ann Lee"


def set_owner(bank, owner=OWNER, account="ann", **fields):
    return run(bank, "set_owner", account, owner=owner, **fields)


def payment(source="ann", target="bob", **fields):
    command = {"do": "schedule", "from": source, "to": target, "day": 2}
    return {**command, "amount": 10, **fields}


@pytest.fixture
def owned(two_accounts):
    """ann belongs to Ann Lee and has a hold and a planned payment to bob."""
    run(two_accounts, "hold", amount=10)
    two_accounts.handle(payment())
    set_owner(two_accounts)
    return two_accounts


NEED_PERMISSION = [
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 1}],
        "amount": 1,
    },
    {"do": "hold", "account": "ann", "amount": 1},
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 1},
    payment(),
    {"do": "cancel_payment", "payment": 1},
    {"do": "freeze", "account": "ann"},
    {"do": "unfreeze", "account": "ann"},
    {"do": "set_limit", "account": "ann", "limit": 5},
    {"do": "set_minimum", "account": "ann", "amount": 5},
    {"do": "set_daily_limit", "account": "ann", "amount": 5},
    {"do": "set_owner", "account": "ann", "owner": "Bo"},
    {"do": "rename", "account": "ann", "name": "anna"},
    # Not empty, so the owner is refused too, but only for that.
    {"do": "close", "account": "ann"},
]

NEED_NONE = [
    {"do": "open", "account": "cat"},
    {"do": "deposit", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "bank", "to": "ann", "amount": 1},
    {"do": "set_fee", "kind": "withdraw", "rate": 1},
    {"do": "interest", "rate": 100},
    {"do": "next_day"},
    {"do": "batch", "commands": []},
    {"do": "balance", "account": "ann"},
    {"do": "history", "account": "ann"},
    {"do": "holds", "account": "ann"},
    {"do": "available", "account": "ann"},
    {"do": "payments"},
    {"do": "accounts"},
    {"do": "total"},
    {"do": "summary", "day": 1},
    {"do": "audit"},
]


def test_every_command_is_covered_above():
    covered = {command["do"] for command in NEED_PERMISSION + NEED_NONE}
    assert covered == set(Bank()._changes) | set(Bank()._reads)


@pytest.mark.parametrize("command", NEED_PERMISSION, ids=lambda c: c["do"])
@pytest.mark.parametrize("by", [{}, {"by": "Bo"}, {"by": " Ann Lee "}, {"by": None}])
def test_only_the_owner_may(owned, command, by):
    assert owned.handle({**command, **by}) == refused("not_allowed")
    answer = owned.handle({**command, "by": OWNER})
    assert answer.get("error") in (None, "not_empty")


@pytest.mark.parametrize("command", NEED_NONE, ids=lambda c: c["do"])
def test_needs_no_permission(owned, command):
    assert owned.handle(command)["ok"]


def test_set_owner_answers_the_owner_before(bank):
    assert set_owner(bank, "  Ann Lee ") == accepted(before=None)
    assert set_owner(bank, "Bo", by=OWNER) == accepted(before=OWNER)
    assert set_owner(bank, None, by="Bo") == accepted(before="Bo")
    assert run(bank, "withdraw", amount=1)["ok"]


@pytest.mark.parametrize("name", ["", "  ", "a" * 13])
def test_bad_owner_name_comes_first(bank, name):
    assert set_owner(bank, name, "nobody") == refused("bad_name")


def test_closed_comes_before_not_allowed(two_accounts):
    set_owner(two_accounts, account="bob")
    run(two_accounts, "close", "bob", by=OWNER)
    assert set_owner(two_accounts, "Bo", "bob") == refused("closed")
    set_owner(two_accounts)
    assert transfer(two_accounts) == refused("closed")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"amount": 1000}),
        ("hold", {"amount": 1000}),
        ("close", {}),
    ],
)
def test_not_allowed_comes_before_later_errors(bank, do, fields):
    set_owner(bank)
    assert run(bank, do, **fields) == refused("not_allowed")


def test_not_allowed_comes_before_frozen_and_daily_limit(bank):
    run(bank, "set_daily_limit", amount=0)
    run(bank, "freeze")
    set_owner(bank)
    assert run(bank, "withdraw", amount=1) == refused("not_allowed")


def test_earlier_errors_come_before_not_allowed(owned):
    assert run(owned, "rename", name="bob") == refused("exists")
    assert transfer(owned, target="ann") == refused("same_account")
    assert run(owned, "hold", amount=0) == refused("bad_amount")


def test_bank_can_have_an_owner(bank):
    set_owner(bank, account="bank")
    assert transfer(bank, "bank", "ann") == refused("not_allowed")
    assert run(bank, "close", "bank") == refused("reserved")
    assert bank.handle({"do": "interest", "rate": 100})["ok"]


def test_planned_payment_needs_none_on_its_day(owned):
    assert owned.handle({"do": "next_day"}) == accepted(day=2, failed=[])
    assert run(owned, "balance", "bob") == accepted(balance=10)


def test_owner_stays_after_rename(bank):
    set_owner(bank)
    run(bank, "rename", name="anna", by=OWNER)
    assert run(bank, "withdraw", "anna", amount=1) == refused("not_allowed")


def test_each_command_in_a_batch_carries_its_own_by(owned):
    withdraw = {"do": "withdraw", "account": "ann", "amount": 1}
    commands = [{**withdraw, "by": OWNER}, withdraw]
    answer = owned.handle({"do": "batch", "commands": commands, "by": OWNER})
    assert answer == {**refused("not_allowed"), "at": 1}
    assert run(owned, "balance") == accepted(balance=100)


def test_undo_takes_back_the_owner_and_keeps_owned_changes(bank):
    set_owner(bank)
    run(bank, "withdraw", amount=1, by=OWNER)
    run(bank, "deposit", amount=5)
    assert undo(bank) == accepted()
    assert run(bank, "balance") == accepted(balance=99)
    assert run(bank, "withdraw", amount=1) == refused("not_allowed")
    undo(bank)
    undo(bank)
    assert run(bank, "withdraw", amount=1) == accepted(balance=99, left=99)
