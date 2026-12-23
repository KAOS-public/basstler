import pytest

from protocol import COMMANDS
from helpers import pay, refused

OK = {"ok": True}
NOT_ALLOWED = refused("not_allowed")
OWNER = "Ann Lee"

# Every command that needs the owner, as it would be given on Ann's account.
GUARDED = {
    "rename": {"account": "ann", "name": "anna"},
    "withdraw": {"account": "ann", "amount": 1},
    "transfer": {"from": "ann", "to": "bob", "amount": 1},
    "split": {"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1},
    "schedule": {"from": "ann", "to": "bob", "amount": 1, "day": 9},
    "cancel_payment": {"payment": 1},
    "hold": {"account": "ann", "amount": 1},
    "release": {"hold": 1},
    "capture": {"hold": 1},
    "freeze": {"account": "ann"},
    "unfreeze": {"account": "ann"},
    "close": {"account": "cid"},
    "set_limit": {"account": "ann", "limit": 5},
    "set_minimum": {"account": "ann", "amount": 5},
    "set_daily_limit": {"account": "ann", "amount": 5},
    "set_owner": {"account": "ann", "owner": None},
}
# Commands that need no permission.
FREE = {
    "open", "deposit", "balance", "payments", "holds", "available", "history",
    "accounts", "total", "audit", "undo", "next_day", "set_fee", "interest",
    "batch", "summary",
}


@pytest.fixture
def bank(ask):
    """Ann Lee owns `ann` (100, a hold, a payment) and `cid` (empty)."""
    for account in ("ann", "bob", "cid"):
        ask("open", account=account)
    ask("deposit", account="ann", amount=100)
    ask("hold", account="ann", amount=10)
    ask("schedule", **{"from": "ann", "to": "bob", "amount": 20, "day": 2})
    for account in ("ann", "cid"):
        ask("set_owner", account=account, owner=OWNER)
    return ask


def test_every_command_is_either_guarded_or_free():
    """A new command has to be put in one of the two."""
    assert set(COMMANDS) == set(GUARDED) | FREE
    assert {do for do, each in COMMANDS.items() if each.asks_owner} == set(GUARDED)


@pytest.mark.parametrize("do", GUARDED)
@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "Bob"}, {"by": "ann lee"}])
def test_only_the_owner_may(bank, do, by):
    assert bank(do, **GUARDED[do], **by) == NOT_ALLOWED
    assert bank(do, **GUARDED[do], by=OWNER)["ok"]


@pytest.mark.parametrize("do", GUARDED)
def test_without_an_owner_anyone_may(bank, do):
    for account in ("ann", "cid"):
        bank("set_owner", account=account, owner=None, by=OWNER)
    assert bank(do, **GUARDED[do], by="Bob")["ok"]


def test_set_owner_answers_with_the_owner_before(ask_ann):
    ask_ann("open")
    assert ask_ann("set_owner", owner=" Ann Lee ") == {**OK, "before": None}
    assert ask_ann("set_owner", owner="Bo", by=" Ann Lee ") == {**OK, "before": OWNER}
    assert ask_ann("set_owner", owner=None, by="Bo") == {**OK, "before": "Bo"}


@pytest.mark.parametrize("owner", [" ", "x" * 13])
def test_bad_owner_name_comes_before_the_account(ask, owner):
    assert ask("set_owner", account="no", owner=owner) == refused("bad_name")


def test_putting_in_and_reading_need_no_permission(bank):
    assert bank("deposit", account="ann", amount=1)["ok"]
    assert pay(bank, 0, source="bob", target="ann") == refused("bad_amount")
    bank("deposit", account="bob", amount=5)
    assert pay(bank, 5, source="bob", target="ann")["ok"]
    for do in ("balance", "history", "holds", "available"):
        assert bank(do, account="ann")["ok"]


def test_whole_bank_commands_and_due_payments_need_none(bank):
    assert bank("set_fee", kind="transfer", rate=100)["ok"]
    assert bank("interest", rate=100)["ok"]
    assert bank("next_day") == {**OK, "day": 2, "failed": []}
    assert bank("balance", account="bob") == {**OK, "balance": 20}
    assert bank("undo") == OK


def test_owned_bank_account_still_pays_interest(ask_ann):
    ask_ann("open")
    ask_ann("deposit", amount=100)
    ask_ann("set_owner", account="bank", owner=OWNER)
    assert ask_ann("withdraw", account="bank", amount=1) == NOT_ALLOWED
    assert ask_ann("interest", rate=100) == {**OK, "paid": 1}


@pytest.mark.parametrize("do", ["withdraw", "hold", "freeze", "set_daily_limit"])
def test_comes_after_closed(bank, do):
    bank("close", account="cid", by=OWNER)
    assert bank(do, account="cid", amount=1) == refused("closed")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann", "amount": 1000}),
        ("set_limit", {"account": "ann", "limit": 0}),
        ("rename", {"account": "ann", "name": "bob"}),
        ("close", {"account": "ann"}),
    ],
)
def test_comes_before_what_follows_closed(bank, do, fields):
    bank("freeze", account="ann", by=OWNER)
    assert bank(do, **fields) == NOT_ALLOWED


def test_owner_goes_with_a_new_name_and_not_to_the_old_one(bank):
    bank("rename", account="ann", name="anna", by=OWNER)
    assert bank("withdraw", account="anna", amount=1) == NOT_ALLOWED
    assert bank("release", hold=1) == NOT_ALLOWED
    assert bank("cancel_payment", payment=1) == NOT_ALLOWED
    bank("open", account="ann")
    assert bank("freeze", account="ann")["ok"]


def test_each_command_in_a_batch_carries_its_own_by(bank):
    step = {"do": "withdraw", "account": "ann", "amount": 1}
    commands = [{**step, "by": OWNER}, step]
    assert bank("batch", commands=commands, by=OWNER) == {**NOT_ALLOWED, "at": 1}
    assert bank("batch", commands=commands[:1])["ok"]


def test_undo_replays_with_by_and_takes_back_the_owner(bank):
    bank("withdraw", account="ann", amount=1, by=OWNER)
    bank("deposit", account="ann", amount=1)
    bank("undo")
    assert bank("balance", account="ann") == {**OK, "balance": 99}
    bank("set_owner", account="ann", owner=None, by=OWNER)
    bank("undo")
    assert bank("withdraw", account="ann", amount=1) == NOT_ALLOWED
