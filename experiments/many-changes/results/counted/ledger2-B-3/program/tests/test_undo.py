import pytest

from bank import Bank
from commands import COMMANDS, execute

OK = {"ok": True}
NOTHING = {"ok": False, "error": "nothing_to_undo"}

# Accepted one after the other; together they use every changing command.
SCRIPT = [
    {"do": "open", "account": " ann "},
    {"do": "open", "account": "bob"},
    {"do": "deposit", "account": "ann", "amount": 1000},
    {"do": "set_limit", "account": "ann", "limit": 50},
    {"do": "set_fee", "kind": "withdraw", "rate": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 200},
    {"do": "set_daily_limit", "account": "ann", "amount": 500},
    {"do": "withdraw", "account": "ann", "amount": 100},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 100},
    {"do": "hold", "account": "ann", "amount": 10},
    {"do": "hold", "account": "ann", "amount": 20},
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 2},
    {"do": "freeze", "account": "bob"},
    {"do": "freeze", "account": "bob"},
    {"do": "unfreeze", "account": "bob"},
    {"do": "open", "account": "cy"},
    {"do": "close", "account": "cy"},
    {"do": "interest", "rate": 500},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2},
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 1, "day": 9},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 9},
    {"do": "cancel_payment", "payment": 3},
    {"do": "next_day"},
    {"do": "batch", "commands": [
        {"do": "deposit", "account": "ann", "amount": 7},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 3},
        {"do": "hold", "account": "bob", "amount": 2},
    ]},
    {"do": "set_minimum", "account": "ann", "amount": 5},
    {"do": "split", "from": "ann", "amount": 11,
     "to": [{"account": "bob", "weight": 2}, {"account": "bank", "weight": 1}]},
    {"do": "rename", "account": "ann", "name": "anna"},
    {"do": "set_owner", "account": "anna", "owner": "Ann Lee"},
]

# Reads and commands whose answers show the state and the next numbers.
PROBES = [
    {"do": "accounts"}, {"do": "total"}, {"do": "audit"}, {"do": "payments"},
    *({"do": do, "account": name}
      for do in ("balance", "history", "holds", "available", "unfreeze")
      for name in ("ann", "anna", "bob", "cy", "bank")),
    {"do": "open", "account": "cy"},
    {"do": "set_limit", "account": "ann", "limit": 50},
    {"do": "set_fee", "kind": "withdraw", "rate": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 200},
    {"do": "hold", "account": "bank", "amount": 1},
    {"do": "deposit", "account": "bob", "amount": 1},
    {"do": "history", "account": "bob"},
    {"do": "withdraw", "account": "ann", "amount": 450},  # what left counts
    {"do": "set_daily_limit", "account": "ann", "amount": None},
    {"do": "next_day"},
]


def after(requests, undos=0):
    bank = Bank()
    for request in requests:
        assert execute(bank, request)["ok"], request
    for _ in range(undos):
        assert execute(bank, {"do": "undo"}) == OK
    return bank


def answers(bank):
    return [execute(bank, probe) for probe in PROBES]


def test_script_uses_every_changing_command():
    changing = {do for do, command in COMMANDS.items()
                if not (command.reads_only or command.unlogged)}
    assert {request["do"] for request in SCRIPT} == changing


@pytest.mark.parametrize("undos", range(len(SCRIPT) + 1))
def test_as_if_never_given(undos):
    kept = len(SCRIPT) - undos
    assert answers(after(SCRIPT, undos)) == answers(after(SCRIPT[:kept]))


def test_nothing_left_after_going_back_to_the_start():
    bank = after(SCRIPT, len(SCRIPT))
    assert execute(bank, {"do": "undo"}) == NOTHING
    assert execute(bank, {"do": "audit"}) == {"ok": True, "commands": []}


def test_nothing_to_undo_on_a_new_bank():
    assert execute(Bank(), {"do": "undo", "account": "", "first": 0}) == NOTHING


def test_reads_refusals_and_undo_are_skipped():
    bank = after(SCRIPT[:2])
    execute(bank, {"do": "balance", "account": "ann"})
    execute(bank, {"do": "open", "account": "ann"})
    assert execute(bank, {"do": "undo"}) == OK
    assert execute(bank, {"do": "audit"}) == {"ok": True, "commands": ["open"]}


def test_work_goes_on_after_undo():
    bank = after(SCRIPT[:3], 1)
    execute(bank, {"do": "deposit", "account": "ann", "amount": 5})
    assert execute(bank, {"do": "history", "account": "ann"})["entries"] == [
        {"number": 1, "kind": "deposit", "amount": 5, "balance": 5, "day": 1}]
    assert execute(bank, {"do": "undo"}) == OK
    assert execute(bank, {"do": "balance", "account": "ann"})["balance"] == 0
