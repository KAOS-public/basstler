import pytest

from bank import Bank
from commands import answer


def do(bank, command, **values):
    return answer(bank, {"do": command, **values})


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


def balances(bank):
    return {
        entry["account"]: entry["balance"]
        for entry in do(bank, "accounts")["accounts"]
    }


def entries(bank, *accounts):
    """The interest entries of the accounts, in the order they were written."""
    found = [
        (entry["number"], account, entry["amount"], entry["balance"])
        for account in accounts
        for entry in do(bank, "history", account=account)["entries"]
        if entry["kind"] == "interest"
    ]
    return [entry[1:] for entry in sorted(found)]


@pytest.fixture
def bank():
    bank = Bank()
    for name, amount in (("bob", 1000), ("Cid", 199), ("ann", 10_000)):
        do(bank, "open", account=name)
        do(bank, "deposit", account=name, amount=amount)
    return bank


def test_pays_out_of_bank_in_the_order_of_lists(bank):
    assert do(bank, "interest", rate=150) == paid(150 + 15 + 2)
    assert balances(bank) == {"ann": 10_150, "bank": -167, "bob": 1015, "Cid": 201}
    assert entries(bank, "ann", "bob", "Cid", "bank") == [
        ("bank", -167, -167),
        ("ann", 150, 10_150),
        ("bob", 15, 1015),
        ("Cid", 2, 201),
    ]


def test_skips_bank_and_balances_not_above_zero(bank):
    do(bank, "open", account="empty")
    do(bank, "open", account="debt")
    do(bank, "set_limit", account="debt", limit=500)
    do(bank, "withdraw", account="debt", amount=500)
    do(bank, "deposit", account="bank", amount=5000)
    assert do(bank, "interest", rate=100) == paid(100 + 10 + 1)
    assert balances(bank)["bank"] == 5000 - 111
    assert entries(bank, "empty", "debt") == []


def test_frozen_accounts_get_interest(bank):
    do(bank, "freeze", account="ann")
    assert do(bank, "interest", rate=100) == paid(111)
    assert balances(bank)["ann"] == 10_100


def test_frozen_bank_refuses_and_changes_nothing(bank):
    do(bank, "freeze", account="bank")
    before = balances(bank)
    assert do(bank, "interest", rate=100) == {"ok": False, "error": "frozen"}
    assert balances(bank) == before


def test_paying_nothing_is_accepted_and_not_recorded(bank):
    do(bank, "freeze", account="bank")
    for name, amount in (("ann", 10_000), ("bob", 1000)):
        do(bank, "withdraw", account=name, amount=amount)
    assert do(bank, "interest", rate=1) == paid(0)
    assert entries(bank, "Cid", "bank") == []
    assert do(bank, "audit")["commands"][-1] == "interest"


def test_money_on_hold_earns_interest(bank):
    do(bank, "hold", account="ann", amount=10_000)
    assert do(bank, "interest", rate=100) == paid(111)


def test_closed_account_gets_nothing(bank):
    do(bank, "withdraw", account="bob", amount=1000)
    do(bank, "close", account="bob")
    assert do(bank, "interest", rate=100) == paid(101)
    assert entries(bank, "bob") == []


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None])
def test_bad_rate(bank, rate):
    assert do(bank, "interest", rate=rate) == {"ok": False, "error": "bad_amount"}


def test_undo_takes_it_all_back(bank):
    before = balances(bank)
    do(bank, "interest", rate=150)
    assert do(bank, "undo") == {"ok": True}
    assert balances(bank) == before
    assert entries(bank, "ann", "bob", "Cid", "bank") == []


def test_refused_batch_takes_interest_back(bank):
    before = balances(bank)
    commands = [{"do": "interest", "rate": 150}, {"do": "interest", "rate": 0}]
    assert do(bank, "batch", commands=commands) == {
        "ok": False,
        "error": "bad_amount",
        "at": 1,
    }
    assert balances(bank) == before
