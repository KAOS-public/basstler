import pytest

from test_accounts import OK, Bank, command, refused
from test_audit import audit, commands

# Leads to a state in which every command that changes something can be accepted.
SETUP = [
    command("open"),
    command("open", "bob"),
    command("open", "eve"),
    command("open", "ice"),
    command("freeze", "ice"),
    command("deposit", amount=1000),
    command("set_fee", kind="withdraw", rate=100),
    command("set_fee", kind="transfer", rate=200),
    command("set_limit", limit=50),
    command("hold", amount=100),
    command("hold", amount=30),
    command("set_daily_limit", amount=500),
    command("next_day"),
    command("withdraw", amount=20),
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 40, "day": 3},
]

CHANGES = [
    command("open", "zed"),
    command("close", "eve"),
    command("rename", name="anna"),
    command("deposit", amount=5),
    command("withdraw", amount=100),
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 100},
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 2}, {"account": "eve", "weight": 1}],
        "amount": 100,
    },
    command("freeze"),
    command("unfreeze", "ice"),
    command("set_limit", limit=7),
    command("set_fee", kind="withdraw", rate=500),
    command("hold", amount=10),
    command("next_day"),
    command("set_daily_limit", amount=None),
    command("set_owner", owner="Ann Lee"),
    command("set_minimum", amount=50),
    command("release", hold=1),
    command("capture", hold=1),
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 1, "day": 9},
    command("cancel_payment", payment=1),
    {"do": "interest", "rate": 100},
    {
        "do": "batch",
        "commands": [command("deposit", amount=5), command("capture", hold=1)],
    },
]

UNDO = {"do": "undo"}


def prepared(*more):
    bank = Bank()
    for each in [*SETUP, *more]:
        assert bank.handle(each)["ok"] is True
    return bank


def everything(bank):
    """All that can be read, and what commands answer that give out numbers."""
    reads = [command(do) for do in ["audit", "accounts", "total", "payments"]]
    for name in ["ann", "anna", "bob", "eve", "ice", "zed", "bank"]:
        reads += [
            command(do, name)
            for do in ["balance", "available", "history", "holds"]
        ]
    probes = [
        command("hold", amount=1),
        command("withdraw", amount=10),
        command("set_limit", limit=60),
        command("set_fee", kind="withdraw", rate=0),
        command("set_fee", kind="transfer", rate=0),
        command("history"),
        command("set_daily_limit", amount=None),
        {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 9},
        command("next_day"),
    ]
    return [bank.handle(each) for each in reads + probes]


def test_every_changing_command_is_tried():
    assert {each["do"] for each in CHANGES} == set(Bank()._writers)


@pytest.mark.parametrize("change", CHANGES, ids=lambda change: change["do"])
def test_undo_leaves_no_trace(change):
    bank = prepared(change)
    assert bank.handle(UNDO) == OK
    assert everything(bank) == everything(prepared())


def test_repeated_back_to_the_very_start():
    bank = prepared()
    for _ in SETUP:
        assert bank.handle(UNDO) == OK
    assert bank.handle(UNDO) == refused("nothing_to_undo")
    assert audit(bank) == commands()
    assert everything(bank) == everything(Bank())


def test_nothing_to_undo_at_first():
    assert Bank().handle(UNDO) == refused("nothing_to_undo")


def test_reading_and_refused_commands_are_skipped():
    bank = Bank()
    bank.handle(command("open"))
    bank.handle(command("deposit", amount=5))
    bank.handle(command("balance"))
    bank.handle(command("withdraw", amount=50))
    assert bank.handle(UNDO) == OK
    assert audit(bank) == commands("open")
    assert bank.handle(command("balance")) == {"ok": True, "balance": 0}


def test_later_changes_to_a_given_command_do_not_matter():
    bank = Bank()
    opening = command("open")
    bank.handle(opening)
    opening["account"] = "bob"
    bank.handle(command("freeze"))
    assert bank.handle(UNDO) == OK
    assert bank.handle(command("balance")) == {"ok": True, "balance": 0}
