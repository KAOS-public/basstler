import pytest

from test_undo import OK, bank_after, probe, undo

from bank import Bank

SETUP = [
    {"do": "open", "account": "ann"},
    {"do": "open", "account": "bob"},
    {"do": "deposit", "account": "ann", "amount": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 100},
    {"do": "hold", "account": "ann", "amount": 10},
]

# Each changes something that a refused batch has to take back.
CHANGES = [
    {"do": "open", "account": "eve"},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 20},
    {"do": "capture", "hold": 1},
    {"do": "hold", "account": "ann", "amount": 5},
    {"do": "set_fee", "kind": "transfer", "rate": 0},
    {"do": "set_limit", "account": "bob", "limit": 9},
    {"do": "freeze", "account": "bob"},
]

TOO_MUCH = {"do": "withdraw", "account": "ann", "amount": 1000}


def batch(bank, *commands):
    return bank.answer({"do": "batch", "commands": list(commands)})


def error(code, **fields):
    return {"ok": False, "error": code, **fields}


def test_results_are_the_answers_of_the_commands_in_order():
    commands = [*CHANGES, {"do": "balance", "account": "bob"}]
    single = bank_after(SETUP)
    answers = [single.answer(command) for command in commands]
    bank = bank_after(SETUP)
    assert batch(bank, *commands) == {"ok": True, "results": answers}
    history = {"do": "history", "account": "ann"}
    assert bank.answer(history) == single.answer(history)


def test_empty_batch_is_accepted():
    assert batch(Bank()) == {"ok": True, "results": []}


def test_audit_lists_a_batch_once():
    bank = bank_after(SETUP[:1])
    audit = {"do": "audit"}
    inside = batch(bank, SETUP[1], audit)["results"][1]
    assert inside == {"ok": True, "commands": ["open"]}
    assert bank.answer(audit) == {"ok": True, "commands": ["open", "batch"]}


def test_one_undo_takes_back_the_whole_batch():
    bank = bank_after(SETUP)
    assert batch(bank, *CHANGES)["ok"]
    assert undo(bank) == OK
    assert probe(bank) == probe(bank_after(SETUP))


@pytest.mark.parametrize("at", range(len(CHANGES) + 1))
def test_refused_batch_changes_nothing(at):
    bank = bank_after(SETUP)
    answer = batch(bank, *CHANGES[:at], TOO_MUCH, *CHANGES[at:])
    # A withdrawal of too much is refused wherever it stands.
    assert answer == error("insufficient", at=at)
    assert probe(bank) == probe(bank_after(SETUP))


def test_refused_batch_keeps_an_earlier_batch():
    bank = bank_after(SETUP)
    batch(bank, *CHANGES[:2])
    assert batch(bank, CHANGES[3], TOO_MUCH) == error("insufficient", at=1)
    expected = bank_after(SETUP)
    batch(expected, *CHANGES[:2])
    assert probe(bank) == probe(expected)


@pytest.mark.parametrize("do", ["erase", ["batch"]])
def test_unknown_command_in_a_batch(do):
    assert batch(Bank(), {"do": do}) == error("unknown_command", at=0)


@pytest.mark.parametrize("inner", [{"do": "batch", "commands": []}, {"do": "undo"}])
def test_batch_or_undo_inside_is_a_bad_command(inner):
    bank = bank_after(SETUP)
    # It wins over the errors of the other commands, wherever it stands.
    assert batch(bank, CHANGES[0], TOO_MUCH, inner) == error("bad_command")
    assert probe(bank) == probe(bank_after(SETUP))
    assert batch(Bank(), inner) == error("bad_command")


def test_changing_a_given_batch_afterwards_has_no_effect():
    command = {"do": "batch", "commands": [dict(SETUP[0])]}
    bank = bank_after([command, SETUP[1]])
    command["commands"][0]["account"] = "eve"
    undo(bank)
    assert bank.answer({"do": "balance", "account": "ann"})["ok"]
