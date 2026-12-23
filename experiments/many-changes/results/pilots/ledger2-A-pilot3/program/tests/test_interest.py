import pytest

from helpers import pay, refused


def paid(amount):
    return {"ok": True, "paid": amount}


@pytest.fixture
def send(ask_ann):
    """Ann holds 1000, Bob 200."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=1000)
    ask_ann("deposit", "bob", amount=200)
    return ask_ann


def balance(send, account):
    return send("balance", account)["balance"]


def last_entry(send, account):
    return send("history", account)["entries"][-1]


def entry(number, amount, balance):
    return {
        "number": number,
        "day": 1,
        "kind": "interest",
        "amount": amount,
        "balance": balance,
    }


def test_is_paid_out_of_bank(send):
    assert send("interest", rate=150) == paid(18)
    assert balance(send, "ann") == 1015
    assert balance(send, "bob") == 203
    assert balance(send, "bank") == -18
    assert send("total") == {"ok": True, "total": 1200}


def test_bank_comes_first_then_the_order_of_lists(send):
    send("open", "Cid")
    send("open", "Abe")
    send("deposit", "Cid", amount=100)
    send("deposit", "Abe", amount=100)
    send("interest", rate=100)
    assert last_entry(send, "bank") == entry(5, -14, -14)
    assert last_entry(send, "Abe") == entry(6, 1, 101)
    assert last_entry(send, "ann") == entry(7, 10, 1010)
    assert last_entry(send, "bob") == entry(8, 2, 202)
    assert last_entry(send, "Cid") == entry(9, 1, 101)


def test_each_share_is_rounded_down(send):
    assert send("interest", rate=49) == paid(4)
    assert balance(send, "ann") == 1004
    assert balance(send, "bob") == 200


@pytest.mark.parametrize("rate", [1, 9])
def test_nothing_to_pay_leaves_no_entries(send, rate):
    send("withdraw", amount=999)
    send("withdraw", "bob", amount=199)
    send("freeze", "bank")
    assert send("interest", rate=rate) == paid(0)
    assert send("history", "bank")["entries"] == []
    assert send("audit")["commands"][-1] == "interest"


def test_only_balances_above_zero_earn(send):
    send("open", "cid")
    send("set_limit", limit=500)
    send("withdraw", amount=1500)
    assert send("interest", rate=10_000) == paid(200)
    assert balance(send, "ann") == -500
    assert balance(send, "cid") == 0


def test_bank_earns_nothing(send):
    pay(send, 500, target="bank")
    assert send("interest", rate=10_000) == paid(700)
    assert balance(send, "bank") == -200


def test_money_on_hold_earns_too(send):
    send("hold", amount=1000)
    assert send("interest", rate=100) == paid(12)
    assert balance(send, "ann") == 1010


def test_frozen_accounts_earn_too(send):
    send("freeze")
    assert send("interest", rate=100) == paid(12)
    assert balance(send, "ann") == 1010
    assert balance(send, "bob") == 202


def test_closed_accounts_are_left_alone(send):
    send("withdraw", "bob", amount=200)
    send("close", "bob")
    assert send("interest", rate=100) == paid(10)
    assert balance(send, "bob") == 0


def test_frozen_bank_cannot_pay(send):
    send("freeze", "bank")
    assert send("interest", rate=100) == refused("frozen")
    assert balance(send, "ann") == 1000


def test_has_no_fee(send):
    for kind in ("withdraw", "transfer"):
        send("set_fee", kind=kind, rate=100)
    send("interest", rate=100)
    assert last_entry(send, "bank")["kind"] == "interest"


@pytest.mark.parametrize("rate", [0, -1, 1.5, 1.0, True, "5", None, [1]])
def test_bad_rate_changes_nothing(send, rate):
    assert send("interest", rate=rate) == refused("bad_amount")
    assert balance(send, "bank") == 0
