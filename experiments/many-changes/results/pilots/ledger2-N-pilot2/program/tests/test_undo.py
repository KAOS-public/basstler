import pytest
from helpers import OK, refused, transfer

from commands import COMMANDS

READS = [
    ("accounts", {}),
    ("total", {}),
    ("audit", {}),
    ("payments", {}),
    *[
        (do, {"account": name})
        for do in ("balance", "history", "holds", "available")
        for name in ("ann", "bob", "bank", "eve")
    ],
]


def snapshot(run):
    return [run(do, **fields) for do, fields in READS]


# One accepted call for every command that does not only read, on top of `ready`.
CHANGES = [
    ("open", {"account": "eve"}),
    ("close", {"account": "eve"}),
    ("rename", {"account": "ann", "name": "eve"}),
    ("deposit", {"account": "ann", "amount": 5}),
    ("withdraw", {"account": "ann", "amount": 5}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 5}),
    ("freeze", {"account": "bob"}),
    ("unfreeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 50}),
    ("set_fee", {"kind": "withdraw", "rate": 500}),
    ("hold", {"account": "ann", "amount": 5}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("interest", {"rate": 500}),
    ("next_day", {}),
    ("set_daily_limit", {"account": "ann", "amount": 50}),
    ("set_minimum", {"account": "ann", "amount": 50}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 5, "day": 3}),
    ("cancel_payment", {"payment": 1}),
    ("set_owner", {"account": "ann", "owner": "Ann"}),
    (
        "split",
        {"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 5},
    ),
]


@pytest.fixture
def ready(busy):
    busy("set_fee", kind="transfer", rate=100)
    busy("schedule", **{"from": "ann", "to": "bob", "amount": 10, "day": 2})
    busy("hold", account="ann", amount=20)
    return busy


def test_every_changing_command_is_covered_here():
    changing = {do for do, command in COMMANDS.items() if not command.reads_only}
    assert {do for do, _ in CHANGES} == changing


@pytest.mark.parametrize("do, fields", CHANGES)
def test_undo_restores_everything(ready, do, fields):
    if do == "close":
        ready("open", account="eve")
    before = snapshot(ready)
    assert ready(do, **fields)["ok"]
    assert ready("undo") == OK
    assert snapshot(ready) == before


def test_nothing_to_undo_at_the_start(run):
    assert run("undo") == refused("nothing_to_undo")
    run("total")
    run("deposit", account="ann", amount=1)
    assert run("undo") == refused("nothing_to_undo")


def test_repeated_undo_goes_back_to_the_very_start(run):
    start = snapshot(run)
    run("open", account="ann")
    run("deposit", account="ann", amount=5)
    assert run("undo") == OK
    assert run("undo") == OK
    assert snapshot(run) == start
    assert run("undo") == refused("nothing_to_undo")


def test_reads_and_refusals_are_skipped(busy):
    busy("balance", account="ann")
    assert not busy("withdraw", account="ann", amount=999)["ok"]
    assert busy("undo") == OK
    assert busy("balance", account="bob") == {"ok": True, "balance": 0}


def test_a_command_that_changed_nothing_is_undone_by_itself(run):
    run("open", account="ann")
    run("freeze", account="ann")
    run("freeze", account="ann")
    run("undo")
    assert run("withdraw", account="ann", amount=1) == refused("frozen")


def test_undo_is_not_audited(busy):
    busy("undo")
    assert busy("audit")["commands"] == ["open", "open", "deposit", "withdraw"]


def test_entry_and_hold_numbers_are_given_out_again(ready):
    transfer(ready, "ann", "bob", 5)
    ready("undo")
    ready("undo")
    assert ready("hold", account="ann", amount=1) == {"ok": True, "hold": 1}
    ready("deposit", account="bob", amount=1)
    numbers = [e["number"] for e in ready("history", account="bob")["entries"]]
    assert numbers == [4, 5]


def test_closed_account_and_its_name_come_back(run):
    run("open", account="ann")
    run("close", account="ann")
    run("undo")
    assert run("deposit", account="ann", amount=1)["ok"]
    run("undo")
    run("undo")
    assert run("open", account="ann") == OK
