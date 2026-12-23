import pytest

from bank import Bank
from test_bank import accepted, refused, run, transfer


def audit(bank, **fields):
    return bank.handle({"do": "audit", **fields})


def test_new_bank_has_accepted_nothing():
    assert audit(Bank()) == accepted(commands=[])


def test_lists_every_accepted_change_oldest_first(bank):
    run(bank, "open", "bob")
    run(bank, "withdraw", amount=1)
    transfer(bank)
    run(bank, "freeze")
    run(bank, "unfreeze")
    run(bank, "set_limit", limit=5)
    names = ["open", "deposit", "open", "withdraw", "transfer"]
    names += ["freeze", "unfreeze", "set_limit"]
    assert audit(bank) == accepted(commands=names)


def test_commands_that_only_read_are_left_out(bank):
    run(bank, "balance")
    run(bank, "history")
    audit(bank)
    assert audit(bank) == accepted(commands=["open", "deposit"])


def test_refused_commands_are_left_out(bank):
    run(bank, "open")
    run(bank, "withdraw", amount=101)
    run(bank, "deposit", amount=0)
    run(bank, "shut")
    assert audit(bank) == accepted(commands=["open", "deposit"])


def test_accepted_command_that_changes_nothing_is_listed(bank):
    run(bank, "unfreeze")
    assert audit(bank)["commands"][-1] == "unfreeze"


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 2)])
def test_first_keeps_only_the_first_names(bank, first, count):
    names = ["open", "deposit"][:count]
    assert audit(bank, first=first) == accepted(commands=names)


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
def test_bad_first(bank, first):
    assert audit(bank, first=first) == refused("bad_amount")


def test_answer_cannot_be_used_to_alter_the_audit(bank):
    audit(bank)["commands"].clear()
    assert audit(bank) == accepted(commands=["open", "deposit"])
