import pytest

from test_accounts import ask, refused, transfer

from bank import Bank


def accounts(bank, **fields):
    return bank.answer({"do": "accounts", **fields})


def total(bank):
    return bank.answer({"do": "total"})


def listed(*pairs):
    entries = [{"account": name, "balance": money} for name, money in pairs]
    return {"ok": True, "accounts": entries}


@pytest.fixture
def bank():
    bank = Bank()
    for name in ["bob", "ann", "Cid", "Ann"]:
        ask(bank, "open", name)
    ask(bank, "deposit", amount=500)
    return bank


def test_new_bank_lists_only_bank():
    assert accounts(Bank()) == listed(("bank", 0))
    assert total(Bank()) == {"ok": True, "total": 0}


def test_accounts_are_sorted_by_name_without_regard_to_case(bank):
    assert accounts(bank) == listed(
        ("bank", 0), ("Ann", 0), ("ann", 500), ("bob", 0), ("Cid", 0)
    )


def test_first_keeps_the_first_accounts_after_sorting(bank):
    assert accounts(bank, first=2) == listed(("bank", 0), ("Ann", 0))


def test_only_the_exact_name_bank_stands_first(bank):
    ask(bank, "open", "Bank")
    names = [entry["account"] for entry in accounts(bank)["accounts"]]
    assert names == ["bank", "Ann", "ann", "Bank", "bob", "Cid"]


def test_bad_first(bank):
    assert accounts(bank, first=0) == refused("bad_amount")


def test_total_is_the_sum_of_all_balances(bank):
    ask(bank, "deposit", "bob", amount=40)
    assert total(bank) == {"ok": True, "total": 540}


def test_total_counts_fees_and_a_negative_bank(bank):
    bank.answer({"do": "set_fee", "kind": "transfer", "rate": 1000})
    transfer(bank, target="bob", amount=100)
    assert total(bank) == {"ok": True, "total": 500}
    ask(bank, "withdraw", "bank", amount=30)
    assert total(bank) == {"ok": True, "total": 470}


def test_the_lists_are_not_audited(bank):
    before = bank.answer({"do": "audit"})
    accounts(bank)
    total(bank)
    assert bank.answer({"do": "audit"}) == before
