import pytest

from commands import HANDLERS, only_reads
from test_undo import everything_seen, new_run, ok, refused

OWNER = "Ann Lee"
FROM_ANN = {"from": "ann", "to": "bob", "amount": 1}
TO_ANN = {"from": "bob", "to": "ann", "amount": 1}

# Commands that need the owner of `ann`; hold 1 and payment 1 are `ann`'s.
GUARDED = [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("transfer", FROM_ANN),
    ("schedule", {**FROM_ANN, "day": 9}),
    ("split", {"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1}),
    ("cancel_payment", {"payment": 1}),
    ("hold", {"account": "ann", "amount": 1}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("set_limit", {"account": "ann", "limit": 1}),
    ("set_daily_limit", {"account": "ann", "amount": 50}),
    ("set_minimum", {"account": "ann", "amount": 1}),
    ("set_owner", {"account": "ann", "owner": "Eve"}),
    ("set_owner", {"account": "ann", "owner": None}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("rename", {"account": "ann", "name": "anna"}),
    ("close", {"account": "ann"}),
]
FREE = [
    ("deposit", {"account": "ann", "amount": 1}),
    ("transfer", TO_ANN),
    ("schedule", {**TO_ANN, "day": 9}),
    ("split", {"from": "bob", "to": [{"account": "ann", "weight": 1}], "amount": 1}),
    ("set_fee", {"kind": "withdraw", "rate": 1}),
    ("interest", {"rate": 100}),
    ("next_day", {}),
    ("undo", {}),
]
NOT_GUARDED_AT_ALL = {"open", "batch"}


@pytest.fixture
def run():
    run = new_run()
    for name in ("ann", "bob"):
        run("open", account=name)
        run("deposit", account=name, amount=100)
    run("hold", account="ann", amount=10)
    run("schedule", **FROM_ANN, day=2)
    assert run("set_owner", account="ann", owner=OWNER) == ok(before=None)
    return run


def test_every_changing_command_is_covered():
    changing = {do for do, handler in HANDLERS.items() if not only_reads(handler)}
    covered = {do for do, _ in GUARDED + FREE}
    assert changing == covered | NOT_GUARDED_AT_ALL


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "Eve"}, {"by": "ann"}])
@pytest.mark.parametrize("do, fields", GUARDED)
def test_others_are_refused_and_nothing_changes(run, do, fields, by):
    before = everything_seen(run)
    assert run(do, **fields, **by) == refused("not_allowed")
    assert everything_seen(run) == before


@pytest.mark.parametrize("do, fields", [c for c in GUARDED if c[0] != "close"])
def test_the_owner_is_allowed(run, do, fields):
    assert run(do, **fields, by=OWNER)["ok"]


@pytest.mark.parametrize("do, fields", FREE)
def test_needs_no_permission(run, do, fields):
    assert run(do, **fields)["ok"]


def test_reading_needs_no_permission(run):
    assert run("balance", account="ann") == ok(balance=100)
    assert run("available", account="ann") == ok(available=90)
    assert run("history", account="ann")["ok"]
    assert run("holds", account="ann")["ok"]


def test_owner_can_be_changed_and_removed(run):
    reply = run("set_owner", account="ann", owner="Eve", by=OWNER)
    assert reply == ok(before=OWNER)
    assert run("freeze", account="ann", by=OWNER) == refused("not_allowed")
    assert run("set_owner", account="ann", owner=None, by="Eve") == ok(before="Eve")
    assert run("freeze", account="ann") == ok()


def test_due_payments_need_no_permission(run):
    assert run("next_day") == ok(day=2, failed=[])
    assert run("balance", account="ann") == ok(balance=99)


def test_the_owner_goes_with_a_renamed_account(run):
    run("rename", account="ann", name="anna", by=OWNER)
    assert run("freeze", account="anna") == refused("not_allowed")
    run("open", account="ann")
    assert run("freeze", account="ann") == ok()


def test_not_allowed_comes_directly_after_closed(run):
    run("freeze", account="ann", by=OWNER)
    assert run("withdraw", account="ann", amount=999) == refused("not_allowed")
    assert run("capture", hold=1) == refused("not_allowed")
    assert run("close", account="ann") == refused("not_allowed")
    run("open", account="eve")
    run("close", account="eve")
    assert run("transfer", **{**FROM_ANN, "to": "eve"}) == refused("closed")


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("release", {"hold": 9}, "unknown_hold"),
        ("cancel_payment", {"payment": 9}, "unknown_payment"),
        ("rename", {"account": "ann", "name": "bob"}, "exists"),
        ("transfer", {**FROM_ANN, "to": "ann"}, "same_account"),
        ("set_owner", {"account": "zed", "owner": "Eve"}, "unknown_account"),
    ],
)
def test_earlier_errors_still_come_first(run, do, fields, code):
    assert run(do, **fields) == refused(code)


def test_closing_would_drop_the_payments_of_another_owner(run):
    run("schedule", **TO_ANN, day=9)
    run("set_owner", account="bob", owner="Bob")
    run("open", account="eve")
    run("schedule", amount=1, day=9, to="eve", **{"from": "bob"}, by="Bob")
    before = everything_seen(run)
    assert run("close", account="eve") == refused("not_allowed")
    assert everything_seen(run) == before
    assert run("close", account="eve", by="Bob") == ok()


def test_each_command_of_a_batch_carries_its_own_by(run):
    withdraw = {"do": "withdraw", "account": "ann", "amount": 1}
    commands = [{**withdraw, "by": OWNER}, withdraw]
    reply = run("batch", commands=commands, by=OWNER)
    assert reply == {**refused("not_allowed"), "at": 1}
    assert run("balance", account="ann") == ok(balance=100)
    assert run("batch", commands=commands[:1])["ok"]


def test_undo_gives_the_earlier_owner_back(run):
    run("set_owner", account="ann", owner=None, by=OWNER)
    assert run("undo") == ok()
    assert run("freeze", account="ann") == refused("not_allowed")
