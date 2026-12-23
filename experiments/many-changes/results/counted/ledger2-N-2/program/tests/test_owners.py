import pytest

from helpers import ask, ok

OWNER = "Ann Lee"
NOT_ALLOWED = {"ok": False, "error": "not_allowed"}
TO_BOB = {"from": "ann", "to": "bob", "amount": 10}


@pytest.fixture
def owned(bank):
    """ann has 500, the hold 1 and the payment 1, and then gets an owner."""
    ok(bank, "hold", account="ann", amount=50)
    ok(bank, "schedule", day=2, **TO_BOB)
    assert ok(bank, "set_owner", account="ann", owner=OWNER) == {"before": None}
    return bank


GUARDED = [
    ("withdraw", {"account": "ann", "amount": 10}),
    ("transfer", TO_BOB),
    ("schedule", {**TO_BOB, "day": 3}),
    ("cancel_payment", {"payment": 1}),
    ("hold", {"account": "ann", "amount": 10}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("set_limit", {"account": "ann", "limit": 10}),
    ("set_daily_limit", {"account": "ann", "amount": 100}),
    ("set_owner", {"account": "ann", "owner": "Eve"}),
    ("set_owner", {"account": "ann", "owner": None}),
    ("rename", {"account": "ann", "name": "anna"}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("close", {"account": "ann"}),
]


@pytest.mark.parametrize("do, fields", GUARDED)
@pytest.mark.parametrize("by", [{}, {"by": "Eve"}, {"by": "ann lee"}, {"by": None}])
def test_others_are_refused_and_change_nothing(owned, do, fields, by):
    before = owned.snapshot()
    assert ask(owned, do, **fields, **by) == NOT_ALLOWED
    after = owned.snapshot()
    for part in ("_balances", "_owners", "_frozen", "_closed", "_accepted"):
        assert after[part] == before[part]
    assert ok(owned, "holds", account="ann") == {"holds": [{"hold": 1, "amount": 50}]}
    assert len(ok(owned, "payments")["payments"]) == 1


@pytest.mark.parametrize("do, fields", [g for g in GUARDED if g[0] != "close"])
def test_owner_is_allowed(owned, do, fields):
    ok(owned, do, **fields, by=OWNER)


def test_owner_can_close(bank):
    ok(bank, "set_owner", account="bob", owner=OWNER)
    ok(bank, "close", account="bob", by=OWNER)


def test_deposits_and_reading_need_no_permission(owned):
    ok(owned, "deposit", account="ann", amount=1)
    ok(owned, "transfer", **{"from": "bank", "to": "ann", "amount": 1})
    for do in ("balance", "history", "holds", "available"):
        ok(owned, do, account="ann")
    for do in ("accounts", "total", "payments", "audit"):
        ok(owned, do)


def test_whole_program_commands_and_due_payments_need_no_permission(owned):
    ok(owned, "set_owner", account="bank", owner="Boss")
    ok(owned, "set_fee", kind="transfer", rate=100)
    ok(owned, "interest", rate=100)
    assert ok(owned, "next_day", by="Eve") == {"day": 2, "failed": []}
    assert ok(owned, "balance", account="bob") == {"balance": 10}
    ok(owned, "undo")


def test_owner_is_replaced_and_removed(owned):
    reply = ok(owned, "set_owner", account="ann", owner=" Bo ", by=OWNER)
    assert reply == {"before": OWNER}
    assert ok(owned, "set_owner", account="ann", owner=None, by="Bo") == {
        "before": "Bo"
    }
    ok(owned, "withdraw", account="ann", amount=1)


@pytest.mark.parametrize("owner", [" ", "a" * 13])
def test_bad_owner_name(bank, owner):
    reply = ask(bank, "set_owner", account="eve", owner=owner)
    assert reply == {"ok": False, "error": "bad_name"}


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("withdraw", {"account": "ann", "amount": 9999}, "not_allowed"),
        ("rename", {"account": "ann", "name": "bob"}, "exists"),
        ("transfer", {**TO_BOB, "to": "ann"}, "same_account"),
        ("transfer", {**TO_BOB, "to": "cy"}, "closed"),
        ("close", {"account": "ann"}, "not_allowed"),
    ],
)
def test_order_of_errors(owned, do, fields, code):
    ok(owned, "open", account="cy")
    ok(owned, "close", account="cy")
    assert ask(owned, do, **fields) == {"ok": False, "error": code}


def test_not_allowed_comes_before_frozen(owned):
    ok(owned, "freeze", account="ann", by=OWNER)
    assert ask(owned, "withdraw", account="ann", amount=1) == NOT_ALLOWED


def test_owner_goes_with_a_renaming(owned):
    ok(owned, "rename", account="ann", name="anna", by=OWNER)
    assert ask(owned, "freeze", account="anna") == NOT_ALLOWED
    ok(owned, "open", account="ann")
    ok(owned, "freeze", account="ann")


def test_each_command_of_a_batch_has_its_own_by(owned):
    withdraw = {"do": "withdraw", "account": "ann", "amount": 1}
    commands = [{**withdraw, "by": OWNER}, withdraw]
    reply = ask(owned, "batch", commands=commands, by=OWNER)
    assert reply == {**NOT_ALLOWED, "at": 1}
    assert ok(owned, "balance", account="ann") == {"balance": 500}
    ok(owned, "batch", commands=[{**withdraw, "by": OWNER}])


def test_undo_replays_with_the_owner_and_takes_it_back(owned):
    ok(owned, "withdraw", account="ann", amount=1, by=OWNER)
    ok(owned, "deposit", account="ann", amount=1)
    ok(owned, "undo")
    assert ok(owned, "balance", account="ann") == {"balance": 499}
    ok(owned, "undo")
    ok(owned, "undo")
    ok(owned, "withdraw", account="ann", amount=1)
