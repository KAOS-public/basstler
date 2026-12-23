import pytest

from test_accounts import ask, refused, transfer
from test_days import next_day

from bank import Bank


def summary(bank, day=1, **fields):
    return bank.answer({"do": "summary", "day": day, **fields})


def item(account, start=0, came_in=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": came_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def of(bank, account, day=1):
    items = summary(bank, day)["accounts"]
    return next(found for found in items if found["account"] == account)


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open", "bob")
    ask(bank, "open")
    ask(bank, "deposit", amount=1000)
    return bank


def test_one_item_for_each_account_in_list_order(bank):
    assert summary(bank) == {
        "ok": True,
        "accounts": [item("bank"), item("ann", came_in=1000, end=1000), item("bob")],
    }


def test_in_out_and_fees(bank):
    for kind in ("withdraw", "transfer"):
        bank.answer({"do": "set_fee", "kind": kind, "rate": 1000})
    ask(bank, "withdraw", amount=100)
    transfer(bank, amount=200)
    assert of(bank, "ann") == item("ann", came_in=1000, out=300, fees=30, end=670)
    assert of(bank, "bob") == item("bob", came_in=200, end=200)
    assert of(bank, "bank") == item("bank", came_in=30, end=30)


def test_money_paid_by_bank_is_out(bank):
    bank.answer({"do": "interest", "rate": 100})
    assert of(bank, "bank") == item("bank", out=10, end=-10)


def test_each_day_has_its_own_figures(bank):
    next_day(bank)
    next_day(bank)
    ask(bank, "withdraw", amount=300)
    next_day(bank)
    assert of(bank, "ann", 1) == item("ann", came_in=1000, end=1000)
    assert of(bank, "ann", 2) == item("ann", start=1000, end=1000)
    assert of(bank, "ann", 3) == item("ann", start=1000, out=300, end=700)
    assert of(bank, "ann", 4) == item("ann", start=700, end=700)


def test_closed_account_is_left_out(bank):
    ask(bank, "close", "bob")
    assert [i["account"] for i in summary(bank)["accounts"]] == ["bank", "ann"]


def test_renamed_account_keeps_its_figures(bank):
    ask(bank, "rename", name="anna")
    assert of(bank, "anna") == item("anna", came_in=1000, end=1000)


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None])
def test_bad_day(bank, day):
    assert summary(bank, day) == refused("bad_day")


def test_first(bank):
    assert summary(bank, first=1) == {"ok": True, "accounts": [item("bank")]}
    assert summary(bank, 9, first=0) == refused("bad_amount")


def test_summary_only_reads(bank):
    before = bank.answer({"do": "audit"})
    summary(bank)
    assert bank.answer({"do": "audit"}) == before
