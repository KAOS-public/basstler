import pytest

from test_bank import accepted, refused, run
from test_history import entry, history


def pay(bank, rate):
    return bank.handle({"do": "interest", "rate": rate})


def paid(amount):
    return accepted(paid=amount, left=None)


def balances(bank):
    answer = bank.handle({"do": "accounts"})
    return {item["account"]: item["balance"] for item in answer["accounts"]}


def open_with(bank, name, amount):
    run(bank, "open", name)
    run(bank, "deposit", name, amount=amount)


def test_interest_is_paid_out_of_bank(bank):
    assert pay(bank, 150) == paid(1)
    assert balances(bank) == {"ann": 101, "bank": -1}


def test_each_account_is_rounded_down_on_its_own(bank):
    open_with(bank, "bob", 199)
    assert pay(bank, 50) == paid(0)
    assert pay(bank, 150) == paid(3)
    assert balances(bank) == {"ann": 101, "bank": -3, "bob": 201}


def test_huge_balance_is_exact(bank):
    run(bank, "deposit", amount=10**30)
    assert pay(bank, 1) == paid(10**26)


def test_entries_are_bank_first_then_by_name(bank):
    open_with(bank, "Cid", 100)
    open_with(bank, "Bob", 100)
    pay(bank, 100)
    assert history(bank, "bank")["entries"] == [entry(4, "interest", -3, -3)]
    for number, name in enumerate(["ann", "Bob", "Cid"], start=5):
        last = history(bank, name)["entries"][-1]
        assert last == entry(number, "interest", 1, 101)


@pytest.mark.parametrize("balance", [0, -50])
def test_no_interest_without_a_balance_above_zero(two_accounts, balance):
    run(two_accounts, "set_limit", "bob", limit=50)
    if balance:
        run(two_accounts, "withdraw", "bob", amount=-balance)
    assert pay(two_accounts, 10_000) == paid(100)
    assert balances(two_accounts)["bob"] == balance


def test_bank_gets_no_interest(bank):
    open_with(bank, "bob", 100)
    bank.handle({"do": "transfer", "from": "bob", "to": "bank", "amount": 100})
    assert pay(bank, 10_000) == paid(100)
    assert balances(bank) == {"ann": 200, "bank": 0, "bob": 0}


def test_frozen_accounts_get_interest(bank):
    open_with(bank, "bob", 100)
    run(bank, "freeze", "bob")
    assert pay(bank, 10_000) == paid(200)
    assert balances(bank) == {"ann": 200, "bank": -200, "bob": 200}


def test_closed_accounts_are_left_alone(two_accounts):
    run(two_accounts, "close", "bob")
    assert pay(two_accounts, 10_000) == paid(100)
    assert history(two_accounts, "bob") == accepted(entries=[])


def test_money_on_hold_earns_interest_and_there_is_no_fee(bank):
    run(bank, "hold", amount=100)
    for kind in ("withdraw", "transfer"):
        bank.handle({"do": "set_fee", "kind": kind, "rate": 5000})
    assert pay(bank, 10_000) == paid(100)
    assert balances(bank) == {"ann": 200, "bank": -100}


def test_frozen_bank_cannot_pay(bank):
    run(bank, "freeze", "bank")
    assert pay(bank, 10_000) == refused("frozen")
    assert balances(bank) == {"ann": 100, "bank": 0}
    assert pay(bank, 1) == paid(0)


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None])
def test_bad_rate(bank, rate):
    assert pay(bank, rate) == refused("bad_amount")
    assert balances(bank) == {"ann": 100, "bank": 0}


def test_interest_can_be_audited_and_undone(bank):
    before = history(bank)
    pay(bank, 10_000)
    assert bank.handle({"do": "audit"})["commands"][-1] == "interest"
    run(bank, "undo")
    assert history(bank) == before
    assert balances(bank) == {"ann": 100, "bank": 0}


def test_interest_in_a_refused_batch_is_taken_back(bank):
    commands = [{"do": "interest", "rate": 10_000}, {"do": "interest", "rate": 0}]
    answer = bank.handle({"do": "batch", "commands": commands})
    assert answer == {"ok": False, "error": "bad_amount", "at": 1}
    assert balances(bank) == {"ann": 100, "bank": 0}
