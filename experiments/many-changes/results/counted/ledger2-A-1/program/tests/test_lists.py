import pytest

from test_accounts import OK, Bank, bank, command, refused  # noqa: F401


def accounts(bank, **fields):
    return bank.handle({"do": "accounts", **fields})


def total(bank):
    return bank.handle({"do": "total"})


def listed(*pairs):
    entries = [{"account": name, "balance": balance} for name, balance in pairs]
    return {"ok": True, "accounts": entries}


def test_only_the_bank_at_the_start():
    assert accounts(Bank()) == listed(("bank", 0))
    assert total(Bank()) == {"ok": True, "total": 0}


def test_every_account_with_its_balance(bank):  # noqa: F811
    bank.handle(command("deposit", amount=500))
    assert accounts(bank) == listed(("bank", 0), ("ann", 500))


def test_sorted_without_regard_to_case_then_by_plain_text(bank):  # noqa: F811
    for name in ["carl", "ann ", "Bob", "Ann", "ANN", "Zoe"]:
        bank.handle(command("open", name))
    names = [entry["account"] for entry in accounts(bank)["accounts"]]
    assert names == ["bank", "ANN", "Ann", "ann", "Bob", "carl", "Zoe"]


def test_total_is_the_sum_of_all_balances_with_the_bank(bank):  # noqa: F811
    bank.handle(command("deposit", amount=500))
    bank.handle(command("set_limit", limit=100))
    assert bank.handle({"do": "set_fee", "kind": "withdraw", "rate": 1000})["ok"]
    bank.handle(command("withdraw", amount=100))
    assert accounts(bank) == listed(("bank", 10), ("ann", 390))
    assert total(bank) == {"ok": True, "total": 400}


def test_total_may_be_below_zero(bank):  # noqa: F811
    assert bank.handle(command("set_limit", limit=100)) == {"ok": True, "before": 0}
    bank.handle(command("withdraw", amount=70))
    assert total(bank) == {"ok": True, "total": -70}


def test_first_cuts_the_sorted_list_short(bank):  # noqa: F811
    assert bank.handle(command("open", "Zoe")) == OK
    assert bank.handle(command("open", "Al")) == OK
    assert accounts(bank, first=2) == listed(("bank", 0), ("Al", 0))
    assert accounts(bank, first=10) == listed(
        ("bank", 0), ("Al", 0), ("ann", 0), ("Zoe", 0)
    )


def test_only_the_account_named_exactly_bank_stands_first(bank):  # noqa: F811
    assert bank.handle(command("open", "Bank")) == OK
    assert accounts(bank) == listed(("bank", 0), ("ann", 0), ("Bank", 0))


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_bad_first(bank, first):  # noqa: F811
    assert accounts(bank, first=first) == refused("bad_amount")
