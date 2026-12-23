import pytest

from test_accounts import Bank, command, refused
from test_audit import audit, commands


def summary(bank, day=1, **more):
    return bank.handle({"do": "summary", "day": day, **more})


def item(account, start=0, received=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": received,
        "out": out,
        "fees": fees,
        "end": end,
    }


def answer(*items):
    return {"ok": True, "accounts": list(items)}


def prepared(*steps):
    bank = Bank()
    for each in [command("open"), *steps]:
        assert bank.handle(each)["ok"] is True
    return bank


NEXT_DAY = {"do": "next_day"}


def test_money_in_out_and_fees():
    bank = prepared(
        command("deposit", amount=100),
        command("set_fee", kind="withdraw", rate=1000),
        NEXT_DAY,
        command("deposit", amount=50),
        command("withdraw", amount=30),
        command("withdraw", amount=20),
    )
    assert summary(bank, 2) == answer(
        item("bank", received=5, end=5),
        item("ann", start=100, received=50, out=50, fees=5, end=95),
    )
    assert summary(bank, 1) == answer(item("bank"), item("ann", received=100, end=100))


def test_quiet_days_and_days_around_them():
    bank = prepared(
        NEXT_DAY,
        command("deposit", amount=10),
        NEXT_DAY,
        NEXT_DAY,
        command("withdraw", amount=4),
    )
    assert summary(bank, 1)["accounts"][1] == item("ann")
    assert summary(bank, 3)["accounts"][1] == item("ann", start=10, end=10)
    assert summary(bank, 4)["accounts"][1] == item("ann", start=10, out=4, end=6)


def test_transfers_and_planned_payments():
    transfer = {"do": "transfer", "from": "ann", "to": "bob", "amount": 10}
    bank = prepared(
        command("open", "bob"),
        command("deposit", amount=100),
        {**transfer, "do": "schedule", "day": 2},
        NEXT_DAY,
        transfer,
    )
    assert summary(bank, 2)["accounts"][1:] == [
        item("ann", start=100, out=20, end=80),
        item("bob", received=20, end=20),
    ]


def test_list_of_accounts_order_closed_and_first():
    bank = prepared(
        command("open", "cid"),
        command("open", "Bob"),
        command("close", "cid"),
    )
    assert summary(bank) == answer(item("bank"), item("ann"), item("Bob"))
    assert summary(bank, first=2) == answer(item("bank"), item("ann"))


def test_history_follows_a_rename():
    bank = prepared(
        command("deposit", amount=7), command("rename", name="anna")
    )
    assert summary(bank)["accounts"][1] == item("anna", received=7, end=7)


@pytest.mark.parametrize("day", [0, -1, 3, 1.0, True, "1", None])
def test_bad_day(day):
    assert summary(prepared(NEXT_DAY), day) == refused("bad_day")


def test_bad_first_comes_before_bad_day():
    assert summary(Bank(), 0, first=0) == refused("bad_amount")


def test_reading_is_not_kept():
    bank = prepared()
    summary(bank)
    assert audit(bank) == commands("open")
