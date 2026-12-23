import pytest

from test_accounts import OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, transfer

UNDO = {"do": "undo"}
NOTHING = refused("nothing_to_undo")


def on_hold(do, number=1):
    return {"do": do, "hold": number}


# Ann has 300 and hold 1 of 100, bob exists, fees are on, carl can be closed.
BEFORE = [
    *ANN_AND_BOB,
    {"do": "set_fee", "kind": "withdraw", "rate": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 100},
    command("open", "carl"),
    command("hold", amount=100),
]

# Everything that can be seen of the program, then changes that show the numbers
# and settings in use.
PROBE = [
    {"do": "accounts"},
    {"do": "total"},
    {"do": "audit"},
    *[
        command(do, name)
        for name in ("ann", "bob", "carl", "bank", "dora")
        for do in ("balance", "history", "holds", "available")
    ],
    command("set_limit", limit=7),
    {"do": "set_fee", "kind": "withdraw", "rate": 1},
    {"do": "set_fee", "kind": "transfer", "rate": 1},
    command("deposit", amount=1000),
    command("withdraw", amount=200),
    transfer(amount=200),
    command("hold", amount=1),
    command("history"),
]

# One of each command that changes something, possible after BEFORE.
CHANGES = [
    command("open", "dora"),
    command("deposit", amount=5),
    command("withdraw", amount=100),
    transfer(amount=100),
    command("freeze"),
    command("unfreeze"),
    command("set_limit", limit=50),
    {"do": "set_fee", "kind": "withdraw", "rate": 900},
    command("close", "carl"),
    command("hold", amount=10),
    on_hold("release"),
    on_hold("capture"),
]


def probe(*commands):
    return run(*commands, *PROBE)[len(commands) :]


@pytest.mark.parametrize("change", CHANGES, ids=lambda change: change["do"])
def test_undone_command_was_never_given(change):
    answers = run(*BEFORE, change, UNDO, *PROBE)
    assert answers[len(BEFORE)]["ok"]
    assert answers[len(BEFORE) + 1] == OK
    assert answers[len(BEFORE) + 2 :] == probe(*BEFORE)


def test_undo_goes_back_to_the_very_start():
    answers = run(*BEFORE, *[UNDO] * len(BEFORE), UNDO, *PROBE)
    assert answers[len(BEFORE) :] == [*[OK] * len(BEFORE), NOTHING, *probe()]


def test_nothing_to_undo_at_the_start():
    assert run(UNDO, UNDO) == [NOTHING, NOTHING]


def test_reading_and_refused_commands_are_passed_over():
    answers = run(
        command("open"),
        command("balance"),
        {"do": "audit"},
        command("open"),
        command("deposit", amount=0),
        UNDO,
        command("balance"),
    )
    assert answers[-2:] == [OK, refused("unknown_account")]


def test_repeated_freeze_is_undone_one_at_a_time():
    freeze = command("freeze")
    deposit = command("deposit", amount=1)
    take = command("withdraw", amount=1)
    answers = run(command("open"), deposit, freeze, freeze, UNDO, take, UNDO, take)
    assert answers[-3] == refused("frozen")
    assert answers[-1] == {**OK, "balance": 0, "left": 0}


def test_undo_takes_back_money_that_reached_a_frozen_account():
    deposit = command("deposit", amount=1)
    answers = run(
        command("open"), command("freeze"), deposit, UNDO, command("balance")
    )
    assert answers[-2:] == [OK, {**OK, "balance": 0}]


def test_commands_after_undo_can_be_undone():
    answer = last(
        *ANN_AND_BOB,
        UNDO,
        command("deposit", amount=7),
        command("deposit", amount=1),
        UNDO,
        command("balance"),
    )
    assert answer == {**OK, "balance": 7}


def test_undo_keeps_large_amounts_exact():
    big = 10**30 + 1
    deposit = command("deposit", amount=big)
    answer = last(command("open"), deposit, deposit, UNDO, command("balance"))
    assert answer == {**OK, "balance": big}


def test_unknown_command_comes_first():
    assert run({"do": "redo"}) == [refused("unknown_command")]
