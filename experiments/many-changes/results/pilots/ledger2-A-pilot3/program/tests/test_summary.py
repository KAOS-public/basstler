import pytest

from helpers import pay, refused


@pytest.fixture
def send(ask_ann):
    """Ann holds 100, Bob nothing."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=100)
    return ask_ann


def item(account, start=0, money_in=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": money_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def summary(ask, day, **fields):
    return ask("summary", day=day, **fields)


def listed(*items):
    return {"ok": True, "accounts": list(items)}


def test_new_bank_lists_only_bank(ask):
    assert summary(ask, 1) == listed(item("bank"))


def test_money_in_out_and_fees_of_a_day(send):
    send("set_fee", kind="withdraw", rate=1000)
    send("next_day")
    send("deposit", amount=50)
    send("withdraw", amount=30)
    pay(send, 20)
    assert summary(send, 2) == listed(
        item("bank", money_in=3, end=3),
        item("ann", start=100, money_in=50, out=50, fees=3, end=97),
        item("bob", money_in=20, end=20),
    )


def test_earlier_and_quiet_days(send):
    send("next_day")
    send("next_day")
    send("withdraw", amount=40)
    assert summary(send, 1)["accounts"][1] == item("ann", money_in=100, end=100)
    assert summary(send, 2)["accounts"][1] == item("ann", start=100, end=100)
    assert summary(send, 3)["accounts"][1] == item("ann", start=100, out=40, end=60)


def test_interest_paid_is_money_out_of_bank(send):
    send("interest", rate=1000)
    assert summary(send, 1) == listed(
        item("bank", out=10, end=-10),
        item("ann", money_in=110, end=110),
        item("bob"),
    )


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None, [1]])
def test_bad_day(send, day):
    assert summary(send, day) == refused("bad_day")


def test_closed_accounts_are_left_out_and_new_names_used(send):
    send("close", "bob")
    send("rename", name="Zed")
    assert summary(send, 1) == listed(
        item("bank"), item("Zed", money_in=100, end=100)
    )


def test_first_keeps_only_the_first_accounts(send):
    assert summary(send, 1, first=1) == listed(item("bank"))
    assert summary(send, 1, first=0) == refused("bad_amount")
    assert summary(send, 0, first=0) == refused("bad_amount")
    assert summary(send, "0", first=0) == refused("bad_day")


def test_is_not_noted_and_works_in_a_batch(send):
    reply = send("batch", commands=[{"do": "summary", "day": 1, "first": 1}])
    assert reply == {"ok": True, "results": [listed(item("bank"))]}
    summary(send, 1)
    assert send("audit")["commands"] == ["open", "open", "deposit", "batch"]
