import pytest

from helpers import ask, ok, refused


def item(account, start=0, came_in=0, out=0, fees=0, end=0):
    money = {"in": came_in, "out": out, "fees": fees}
    return {"account": account, "start": start, **money, "end": end}


def summary(bank, day, **fields):
    return ok(bank, "summary", day=day, **fields)["accounts"]


def test_money_in_out_and_fees_of_a_day(bank):
    ok(bank, "set_fee", kind="withdraw", rate=1000)
    ok(bank, "next_day")
    ok(bank, "deposit", account="ann", amount=50)
    ok(bank, "withdraw", account="ann", amount=100)
    ok(bank, "transfer", **{"from": "ann", "to": "bob"}, amount=30)

    assert summary(bank, 2) == [
        item("bank", came_in=10, end=10),
        item("ann", start=500, came_in=50, out=130, fees=10, end=410),
        item("bob", came_in=30, end=30),
    ]


def test_earlier_and_quiet_days(bank):
    ok(bank, "next_day")
    ok(bank, "next_day")
    ok(bank, "deposit", account="bob", amount=7)

    assert summary(bank, 1)[1:] == [
        item("ann", came_in=500, end=500),
        item("bob"),
    ]
    assert summary(bank, 2)[1] == item("ann", start=500, end=500)


def test_money_the_bank_pays_is_out(bank):
    ok(bank, "interest", rate=100)

    assert summary(bank, 1)[0] == item("bank", out=5, end=-5)


@pytest.mark.parametrize("day", [0, -1, 2, "1", 1.0, True, None])
def test_day_not_reached_is_refused(bank, day):
    assert ask(bank, "summary", day=day) == refused("bad_day")


def test_bad_first_comes_before_bad_day(bank):
    assert ask(bank, "summary", day=0, first=0) == refused("bad_amount")


def test_first_cuts_the_list(bank):
    assert summary(bank, 1, first=1) == [item("bank")]


def test_renamed_and_closed_accounts(bank):
    ok(bank, "rename", account="ann", name="zoe")
    ok(bank, "close", account="bob")
    ok(bank, "open", account="ann")

    assert summary(bank, 1) == [
        item("bank"),
        item("ann"),
        item("zoe", came_in=500, end=500),
    ]


def test_summary_only_reads(bank):
    before = ok(bank, "audit")
    summary(bank, 1)

    assert ok(bank, "audit") == before
