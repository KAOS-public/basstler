import pytest

from bank import Bank
from test_bank import accepted, refused, run, transfer


def accounts(bank, **fields):
    return bank.handle({"do": "accounts", **fields})


def total(bank, **fields):
    return bank.handle({"do": "total", **fields})


def entry(name, balance):
    return {"account": name, "balance": balance}


def names(bank):
    return [each["account"] for each in accounts(bank)["accounts"]]


def test_new_bank_has_only_the_bank():
    assert accounts(Bank()) == accepted(accounts=[entry("bank", 0)])
    assert total(Bank()) == accepted(total=0)


def test_lists_every_account_with_its_balance(two_accounts):
    expected = [entry("bank", 0), entry("ann", 100), entry("bob", 0)]
    assert accounts(two_accounts) == accepted(accounts=expected)


def test_sorted_without_regard_to_case_then_as_plain_text():
    bank = Bank()
    for name in ["bob", "ann", "Zed", "Ann", "Bea", "aNN"]:
        run(bank, "open", name)
    assert names(bank) == ["bank", "Ann", "aNN", "ann", "Bea", "bob", "Zed"]


def test_only_the_bank_itself_stands_first():
    bank = Bank()
    for name in ["Bank", "abe"]:
        run(bank, "open", name)
    assert names(bank) == ["bank", "abe", "Bank"]


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (9, 3)])
def test_first_keeps_the_first_accounts_in_order(two_accounts, first, count):
    expected = [entry("bank", 0), entry("ann", 100), entry("bob", 0)][:count]
    assert accounts(two_accounts, first=first) == accepted(accounts=expected)


@pytest.mark.parametrize("first", [0, True, None])
def test_bad_first(bank, first):
    assert accounts(bank, first=first) == refused("bad_amount")


def test_total_is_the_sum_of_all_balances(two_accounts):
    run(two_accounts, "deposit", "bob", amount=50)
    assert total(two_accounts) == accepted(total=150)
    transfer(two_accounts, amount=30)
    assert total(two_accounts) == accepted(total=150)


def test_total_counts_the_fees_of_the_bank(two_accounts):
    two_accounts.handle({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    run(two_accounts, "withdraw", amount=50)
    assert accounts(two_accounts)["accounts"][0] == entry("bank", 5)
    assert total(two_accounts) == accepted(total=50)


def test_total_with_balances_below_zero(bank):
    run(bank, "set_limit", "bank", limit=0)
    run(bank, "withdraw", "bank", amount=300)
    assert total(bank) == accepted(total=-200)


def test_total_ignores_first(bank):
    assert total(bank, first=0) == accepted(total=100)


def test_audit_leaves_them_out(bank):
    accounts(bank)
    total(bank)
    commands = bank.handle({"do": "audit"})["commands"]
    assert commands == ["open", "deposit"]
