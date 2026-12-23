import pytest

from helpers import pay, refused
from protocol import COMMANDS

OK = {"ok": True}

SETUP = [
    ("open", {"account": "ann"}),
    ("open", {"account": "bob"}),
    ("open", {"account": "cid"}),
    ("deposit", {"account": "ann", "amount": 1000}),
    ("set_fee", {"kind": "withdraw", "rate": 100}),
    ("set_fee", {"kind": "transfer", "rate": 200}),
    ("set_limit", {"account": "ann", "limit": 50}),
    ("hold", {"account": "ann", "amount": 100}),
    ("next_day", {}),
    ("set_daily_limit", {"account": "ann", "amount": 900}),
    ("withdraw", {"account": "ann", "amount": 10}),
    ("freeze", {"account": "bob"}),
    ("schedule", {"from": "ann", "to": "cid", "amount": 20, "day": 3}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 20, "day": 3}),
]

CHANGES = [
    ("open", {"account": "dee"}),
    ("rename", {"account": "ann", "name": "dee"}),
    ("deposit", {"account": "ann", "amount": 7}),
    ("withdraw", {"account": "ann", "amount": 300}),
    ("transfer", {"from": "ann", "to": "cid", "amount": 300}),
    (
        "split",
        {
            "from": "ann",
            "to": [{"account": "cid", "weight": 2}, {"account": "bank", "weight": 1}],
            "amount": 100,
        },
    ),
    ("hold", {"account": "ann", "amount": 5}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("freeze", {"account": "ann"}),
    ("freeze", {"account": "bob"}),
    ("unfreeze", {"account": "bob"}),
    ("close", {"account": "cid"}),
    ("set_limit", {"account": "ann", "limit": 0}),
    ("set_fee", {"kind": "withdraw", "rate": 5}),
    ("set_minimum", {"account": "ann", "amount": 500}),
    ("interest", {"rate": 150}),
    ("set_owner", {"account": "ann", "owner": "Ann Lee"}),
    ("next_day", {}),
    ("set_daily_limit", {"account": "ann", "amount": None}),
    ("schedule", {"from": "cid", "to": "ann", "amount": 1, "day": 9}),
    ("cancel_payment", {"payment": 1}),
    (
        "batch",
        {
            "commands": [
                {"do": "open", "account": "dee"},
                {"do": "release", "hold": 1},
                {"do": "hold", "account": "ann", "amount": 3},
                {"do": "transfer", "from": "ann", "to": "cid", "amount": 300},
                {"do": "set_fee", "kind": "withdraw", "rate": 5},
                {"do": "unfreeze", "account": "bob"},
            ]
        },
    ),
]

ACCOUNTS = ("ann", "bob", "cid", "dee", "bank")


def everything(ask):
    """All that can be read of the bank."""
    seen = [ask("accounts"), ask("total"), ask("audit"), ask("payments")]
    for account in ACCOUNTS:
        for do in ("balance", "history", "holds", "available"):
            seen.append(ask(do, account=account))
    return seen


def what_comes_next(ask):
    """Answers that show the numbers, fees, limits and states in use."""
    return [
        ask("hold", account="ann", amount=1),
        ask("schedule", **{"from": "ann", "to": "cid", "amount": 2, "day": 3}),
        ask("next_day"),
        pay(ask, 100, target="cid"),
        ask("withdraw", account="ann", amount=100),
        ask("deposit", account="bob", amount=1),
        ask("set_limit", account="ann", limit=500),
        ask("set_fee", kind="withdraw", rate=0),
        ask("set_fee", kind="transfer", rate=0),
        ask("open", account="dee"),
        *everything(ask),
    ]


def run(ask, commands):
    for do, fields in commands:
        assert ask(do, **fields)["ok"], do


def test_every_changing_command_is_tried():
    changing = {name for name, command in COMMANDS.items() if command.is_noted}
    assert changing == {do for do, _ in SETUP + CHANGES}


@pytest.mark.parametrize("change", CHANGES, ids=lambda change: change[0])
def test_as_if_never_given(ask, change):
    run(ask, SETUP)
    before = everything(ask)
    run(ask, [change])
    assert ask("undo") == OK
    assert everything(ask) == before
    after_undo = what_comes_next(ask)
    while ask("undo") == OK:
        pass
    run(ask, SETUP)
    assert what_comes_next(ask) == after_undo


def test_goes_back_step_by_step_to_the_start(ask):
    start = everything(ask)
    states = []
    for command in SETUP:
        states.append(everything(ask))
        run(ask, [command])
    for state in reversed(states):
        assert ask("undo") == OK
        assert everything(ask) == state
    assert everything(ask) == start
    assert ask("undo") == refused("nothing_to_undo")


def test_nothing_to_undo_at_the_start(ask):
    assert ask("undo") == refused("nothing_to_undo")
    assert ask("audit") == {"ok": True, "commands": []}


def test_skips_reads_and_refused_commands(ask):
    ask("open", account="ann")
    ask("deposit", account="ann", amount=5)
    ask("withdraw", account="ann", amount=6)
    ask("balance", account="ann")
    ask("audit")
    assert ask("undo") == OK
    assert ask("balance", account="ann") == {"ok": True, "balance": 0}
    assert ask("audit") == {"ok": True, "commands": ["open"]}


def test_numbers_are_given_out_again(ask_ann):
    ask_ann("open")
    ask_ann("deposit", amount=10)
    assert ask_ann("hold", amount=1) == {"ok": True, "hold": 1}
    ask_ann("undo")
    assert ask_ann("hold", amount=2) == {"ok": True, "hold": 1}


def test_names_are_replayed_as_they_were_accepted(ask_ann):
    ask_ann("open", account=" ann ")
    ask_ann("deposit", amount=3)
    ask_ann("deposit", amount=4)
    ask_ann("undo")
    assert ask_ann("balance") == {"ok": True, "balance": 3}
