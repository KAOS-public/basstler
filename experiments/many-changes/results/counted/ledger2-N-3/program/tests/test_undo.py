import pytest

from bank import Bank

OK = {"ok": True}
NOTHING = {"ok": False, "error": "nothing_to_undo"}

# Accepted commands, among them every command that does more than read.
STORY = [
    {"do": "open", "account": " ann "},
    {"do": "open", "account": "bob"},
    {"do": "deposit", "account": "ann", "amount": 1000},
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
    {"do": "unfreeze", "account": "bob"},
    {"do": "withdraw", "account": "bob", "amount": 98},
    {"do": "deposit", "account": "bob", "amount": 1},
    {"do": "withdraw", "account": "bob", "amount": 1},
    {"do": "close", "account": "bob"},
    {"do": "interest", "rate": 150},
    {
        "do": "batch",
        "commands": [
            {"do": "deposit", "account": "ann", "amount": 500},
            {"do": "hold", "account": "ann", "amount": 5},
            {"do": "transfer", "from": "ann", "to": "bank", "amount": 10},
        ],
    },
    {"do": "set_daily_limit", "account": "ann", "amount": 5000},
    {"do": "next_day"},
    {"do": "withdraw", "account": "ann", "amount": 10},
    {"do": "set_daily_limit", "account": "ann", "amount": None},
    {"do": "schedule", "from": "ann", "to": "bank", "amount": 3, "day": 3},
    {"do": "schedule", "from": "ann", "to": "bank", "amount": 4, "day": 9},
    {"do": "cancel_payment", "payment": 2},
    {"do": "schedule", "from": "bank", "to": "ann", "amount": 5, "day": 3},
    {"do": "next_day"},
    {"do": "schedule", "from": "ann", "to": "bank", "amount": 2, "day": 8},
    {"do": "freeze", "account": "ann"},
    {"do": "rename", "account": "ann", "name": "anna"},
    {"do": "set_owner", "account": "anna", "owner": "Ann Lee"},
    {"do": "set_minimum", "account": "anna", "amount": 5, "by": "Ann Lee"},
    {
        "do": "split",
        "from": "bank",
        "to": [{"account": "anna", "weight": 1}],
        "amount": 6,
    },
]

# They show the state, also the next numbers and what is allowed now.
PROBES = [
    {"do": "audit"},
    {"do": "accounts"},
    {"do": "total"},
    {"do": "payments"},
    *(
        {"do": do, "account": account}
        for do in ("balance", "history", "holds", "available")
        for account in ("ann", "anna", "bob", "bank")
    ),
    {"do": "hold", "account": "ann", "amount": 1},
    {"do": "deposit", "account": "bob", "amount": 7},
    {"do": "withdraw", "account": "ann", "amount": 100},
    {"do": "set_limit", "account": "ann", "limit": 0},
    {"do": "set_fee", "kind": "transfer", "rate": 0},
    {"do": "history", "account": "ann"},
    {"do": "set_daily_limit", "account": "ann", "amount": None},
    {"do": "schedule", "from": "ann", "to": "bank", "amount": 1, "day": 99},
    {"do": "next_day"},
    {"do": "freeze", "account": "anna"},
]


def bank_after(commands):
    bank = Bank()
    for command in commands:
        assert bank.answer(command)["ok"], command
    return bank


def probe(bank):
    return [bank.answer(command) for command in PROBES]


def undo(bank):
    return bank.answer({"do": "undo"})


def test_story_uses_every_changing_command():
    assert {command["do"] for command in STORY} == set(Bank()._changes)


@pytest.mark.parametrize("length", range(1, len(STORY) + 1))
def test_undo_is_as_if_the_command_was_never_given(length):
    bank = bank_after(STORY[:length])
    assert undo(bank) == OK
    assert probe(bank) == probe(bank_after(STORY[: length - 1]))


def test_undo_goes_back_to_the_very_start():
    bank = bank_after(STORY)
    for _ in STORY:
        assert undo(bank) == OK
    assert undo(bank) == NOTHING
    assert probe(bank) == probe(Bank())


def test_new_bank_has_nothing_to_undo():
    assert undo(Bank()) == NOTHING


def test_reading_and_refused_commands_are_passed_over():
    bank = bank_after(STORY[:2])
    bank.answer({"do": "balance", "account": "ann"})
    bank.answer({"do": "audit"})
    assert not bank.answer({"do": "open", "account": "ann"})["ok"]
    assert undo(bank) == OK
    assert bank.answer({"do": "audit"}) == {"ok": True, "commands": ["open"]}


def test_commands_after_an_undo_can_be_undone():
    bank = bank_after(STORY[:3])
    undo(bank)
    bank.answer({"do": "deposit", "account": "bob", "amount": 5})
    undo(bank)
    assert probe(bank) == probe(bank_after(STORY[:2]))


def test_changing_a_given_command_afterwards_has_no_effect():
    command = {"do": "open", "account": "ann"}
    bank = bank_after([command, {"do": "open", "account": "bob"}])
    command["account"] = "eve"
    undo(bank)
    assert bank.answer({"do": "balance", "account": "ann"})["ok"]
