import pytest

from bank import Bank
from commands import answer

OK = {"ok": True}
NOTHING = {"ok": False, "error": "nothing_to_undo"}

# Every command that does not only read, each accepted in this order.
CHANGES = [
    {"do": "open", "account": "ann"},
    {"do": "open", "account": " bob "},
    {"do": "deposit", "account": "ann", "amount": 500},
    {"do": "set_fee", "kind": "withdraw", "rate": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 200},
    {"do": "set_limit", "account": "ann", "limit": 50},
    {"do": "withdraw", "account": "ann", "amount": 100},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 100},
    {"do": "hold", "account": "ann", "amount": 30},
    {"do": "hold", "account": "ann", "amount": 40},
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 2},
    {"do": "freeze", "account": "bob"},
    {"do": "freeze", "account": "bob"},
    {"do": "unfreeze", "account": "bob"},
    {"do": "open", "account": "eve"},
    {"do": "close", "account": "eve"},
    {"do": "rename", "account": "bob", "name": "rob"},
    {"do": "rename", "account": "rob", "name": "bob"},
    {
        "do": "batch",
        "commands": [
            {"do": "deposit", "account": "ann", "amount": 20},
            {"do": "transfer", "from": "ann", "to": "bob", "amount": 10},
            {"do": "hold", "account": "bob", "amount": 5},
        ],
    },
]

# Between them these show all the state, including the numbers given out next.
PROBES = [
    {"do": "audit"},
    {"do": "accounts"},
    {"do": "total"},
    *(
        {"do": do, "account": account}
        for do in ("history", "holds", "available")
        for account in ("ann", "bob", "eve", "bank")
    ),
    {"do": "open", "account": "eve"},
    {"do": "deposit", "account": "bob", "amount": 1},
    {"do": "withdraw", "account": "ann", "amount": 10},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 10},
    {"do": "set_limit", "account": "ann", "limit": 0},
    {"do": "set_fee", "kind": "withdraw", "rate": 0},
    {"do": "set_fee", "kind": "transfer", "rate": 0},
    {"do": "hold", "account": "bank", "amount": 1},
    {"do": "history", "account": "bob"},
]


def bank_after(commands):
    bank = Bank()
    for command in commands:
        assert answer(bank, command)["ok"], command
    return bank


def probe(bank):
    return [answer(bank, request) for request in PROBES]


@pytest.mark.parametrize("kept", range(len(CHANGES)))
def test_undo_leaves_everything_as_if_the_commands_were_never_given(kept):
    bank = bank_after(CHANGES)
    for _ in CHANGES[kept:]:
        assert answer(bank, {"do": "undo"}) == OK
    assert probe(bank) == probe(bank_after(CHANGES[:kept]))


def test_nothing_to_undo():
    bank = Bank()
    assert answer(bank, {"do": "undo"}) == NOTHING
    answer(bank, CHANGES[0])
    assert answer(bank, {"do": "undo"}) == OK
    assert answer(bank, {"do": "undo"}) == NOTHING


def test_reading_and_refused_commands_are_passed_over():
    bank = bank_after(CHANGES[:3])
    answer(bank, {"do": "balance", "account": "ann"})
    answer(bank, {"do": "withdraw", "account": "ann", "amount": 999})
    assert answer(bank, {"do": "undo"}) == OK
    assert answer(bank, {"do": "balance", "account": "ann"}) == {"ok": True, "balance": 0}
    assert answer(bank, {"do": "audit"})["commands"] == ["open", "open"]


def test_changing_the_request_afterwards_does_not_change_what_is_replayed():
    bank = bank_after(CHANGES[:1])
    request = {"do": "deposit", "account": "ann", "amount": 5}
    answer(bank, request)
    request["amount"] = 7
    answer(bank, {"do": "freeze", "account": "ann"})
    answer(bank, {"do": "undo"})
    assert answer(bank, {"do": "balance", "account": "ann"}) == {"ok": True, "balance": 5}


def test_undo_takes_back_money_that_reached_a_frozen_account():
    bank = Bank()
    answer(bank, {"do": "open", "account": "ann"})
    answer(bank, {"do": "freeze", "account": "ann"})
    answer(bank, {"do": "deposit", "account": "ann", "amount": 5})
    assert answer(bank, {"do": "undo"}) == {"ok": True}
    assert answer(bank, {"do": "balance", "account": "ann"})["balance"] == 0
