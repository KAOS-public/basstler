import pytest

from test_accounts import ask, balance_of, refused, transfer

from bank import Bank

OK = {"ok": True}


@pytest.fixture
def bank():
    """ann is closed after some use; bob is open with 50."""
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=30)
    ask(bank, "withdraw", amount=30)
    ask(bank, "deposit", "bob", amount=50)
    assert ask(bank, "close") == OK
    return bank


def test_closed_account_still_answers_balance_and_history(bank):
    assert ask(bank, "balance") == balance_of(0)
    entries = ask(bank, "history")["entries"]
    assert [entry["amount"] for entry in entries] == [30, -30]


@pytest.mark.parametrize(
    "command",
    [
        {"do": "deposit", "account": "ann", "amount": 1},
        {"do": "withdraw", "account": "ann", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 51},
        {"do": "freeze", "account": "ann"},
        {"do": "unfreeze", "account": "ann"},
        {"do": "set_limit", "account": "ann", "limit": 10},
        {"do": "close", "account": "ann"},
    ],
)
def test_other_commands_are_refused_and_change_nothing(bank, command):
    reads = [
        {"do": "accounts"},
        {"do": "audit"},
        {"do": "history", "account": "ann"},
        {"do": "history", "account": "bob"},
    ]
    before = [bank.answer(read) for read in reads]
    assert bank.answer(command) == refused("closed")
    assert [bank.answer(read) for read in reads] == before


@pytest.mark.parametrize(
    "source, target, amount, error",
    [
        ("ann", "bob", 0, "bad_amount"),
        ("ann", "eve", 1, "unknown_account"),
        ("eve", "ann", 1, "unknown_account"),
        ("ann", "ann", 1, "same_account"),
    ],
)
def test_earlier_errors_win_over_closed(bank, source, target, amount, error):
    assert transfer(bank, source, target, amount) == refused(error)


@pytest.mark.parametrize("name", ["ann", " ann "])
def test_name_stays_taken(bank, name):
    assert ask(bank, "open", name) == refused("exists")


def test_closed_account_is_not_listed(bank):
    listed = bank.answer({"do": "accounts"})["accounts"]
    assert [entry["account"] for entry in listed] == ["bank", "bob"]
    first = bank.answer({"do": "accounts", "first": 1})["accounts"]
    assert [entry["account"] for entry in first] == ["bank"]


def test_close_is_audited(bank):
    assert bank.answer({"do": "audit", "first": 9})["commands"][-1] == "close"


@pytest.mark.parametrize("amount", [1, -1])
def test_balance_must_be_zero(amount):
    bank = Bank()
    ask(bank, "open")
    ask(bank, "set_limit", limit=1)
    do = "deposit" if amount > 0 else "withdraw"
    ask(bank, do, amount=1)
    assert ask(bank, "close") == refused("not_empty")
    assert ask(bank, "balance") == balance_of(amount)


def test_frozen_account_with_zero_balance_can_be_closed():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "freeze")
    assert ask(bank, "close") == OK
    assert ask(bank, "deposit", amount=1) == refused("closed")


@pytest.mark.parametrize("balance", [0, 5])
def test_bank_cannot_be_closed(balance):
    bank = Bank()
    if balance:
        ask(bank, "deposit", "bank", amount=balance)
    ask(bank, "freeze", "bank")
    assert ask(bank, "close", "bank") == refused("reserved")


def test_unknown_account(bank):
    assert ask(bank, "close", "eve") == refused("unknown_account")
