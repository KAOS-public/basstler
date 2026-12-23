import pytest

from test_accounts import ask, refused, transfer

from bank import Bank


def audit(bank, **fields):
    return bank.answer({"do": "audit", **fields})


def listed(*names):
    return {"ok": True, "commands": list(names)}


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=5)
    return bank


def test_new_bank_has_nothing_to_audit():
    assert audit(Bank()) == listed()


def test_every_accepted_change_is_listed_oldest_first(bank):
    ask(bank, "withdraw", amount=1)
    transfer(bank)
    ask(bank, "freeze")
    ask(bank, "freeze")
    ask(bank, "unfreeze")
    ask(bank, "set_limit", limit=0)
    assert audit(bank) == listed(
        "open",
        "open",
        "deposit",
        "withdraw",
        "transfer",
        "freeze",
        "freeze",
        "unfreeze",
        "set_limit",
    )


def test_reading_and_refused_commands_are_left_out(bank):
    ask(bank, "balance")
    ask(bank, "history")
    audit(bank)
    assert ask(bank, "open") == refused("exists")
    assert ask(bank, "withdraw", amount=6) == refused("insufficient")
    assert ask(bank, "erase") == refused("unknown_command")
    assert audit(bank) == listed("open", "open", "deposit")


def test_first_keeps_the_first_names(bank):
    assert audit(bank, first=1) == listed("open")
    assert audit(bank, first=99) == listed("open", "open", "deposit")


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_bad_first(bank, first):
    assert audit(bank, first=first) == refused("bad_amount")


def test_changing_an_answer_leaves_the_audit_alone(bank):
    audit(bank)["commands"].clear()
    assert audit(bank) == listed("open", "open", "deposit")
