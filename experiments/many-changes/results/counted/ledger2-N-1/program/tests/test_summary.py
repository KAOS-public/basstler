import pytest

# The day summary, with the helpers of the basic and the day tests.
from test_bank import accepted, refused, run, transfer
from test_days import next_day


def summary(bank, day, **fields):
    return bank.handle({"do": "summary", "day": day, **fields})


def item(account, start=0, money_in=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": money_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def test_sums_up_a_day_with_fees(two_accounts):
    two_accounts.handle({"do": "set_fee", "kind": "transfer", "rate": 1000})
    next_day(two_accounts)
    run(two_accounts, "deposit", amount=50)
    transfer(two_accounts, amount=30)
    assert summary(two_accounts, 2) == accepted(
        accounts=[
            item("bank", money_in=3, end=3),
            item("ann", start=100, money_in=50, out=30, fees=3, end=117),
            item("bob", money_in=30, end=30),
        ]
    )


def test_earlier_days_and_days_without_entries(bank):
    next_day(bank)
    next_day(bank)
    run(bank, "withdraw", amount=40)
    assert summary(bank, 1)["accounts"][1] == item("ann", money_in=100, end=100)
    assert summary(bank, 2)["accounts"][1] == item("ann", start=100, end=100)
    assert summary(bank, 3)["accounts"][1] == item("ann", start=100, out=40, end=60)


def test_bank_below_zero(bank):
    bank.handle({"do": "interest", "rate": 1000})
    assert summary(bank, 1)["accounts"][0] == item("bank", out=10, end=-10)


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None])
def test_bad_day(bank, day):
    assert summary(bank, day) == refused("bad_day")


def test_closed_accounts_are_left_out(two_accounts):
    run(two_accounts, "close", "bob")
    names = [a["account"] for a in summary(two_accounts, 1)["accounts"]]
    assert names == ["bank", "ann"]


def test_renamed_account_keeps_its_day(bank):
    run(bank, "rename", name="anna")
    assert summary(bank, 1)["accounts"][1] == item("anna", money_in=100, end=100)


def test_can_carry_first(bank):
    assert summary(bank, 1, first=1) == accepted(accounts=[item("bank")])
    assert summary(bank, 9, first=0) == refused("bad_amount")


def test_only_reads(bank):
    summary(bank, 1)
    assert bank.handle({"do": "audit"}) == accepted(commands=["open", "deposit"])
