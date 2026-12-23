import pytest

from helpers import pay, refused

OK = {"ok": True}
OVER = refused("over_daily_limit")


@pytest.fixture
def send(ask_ann):
    """Ann holds 1000, Bob nothing."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=1000)
    return ask_ann


def limit(send, amount, account="ann"):
    return send("set_daily_limit", account, amount=amount)


def test_days_count_up_from_one(ask):
    assert ask("next_day") == {"ok": True, "day": 2, "failed": []}
    assert ask("next_day") == {"ok": True, "day": 3, "failed": []}


def test_history_names_the_day_of_each_entry(send):
    send("set_fee", kind="transfer", rate=100)
    send("next_day")
    pay(send, 100)
    send("next_day")
    send("deposit", amount=1)
    assert [each["day"] for each in send("history")["entries"]] == [1, 2, 2, 3]
    assert [each["day"] for each in send("history", "bob")["entries"]] == [2]
    assert [each["day"] for each in send("history", "bank")["entries"]] == [2]


def test_answers_with_the_limit_valid_until_then(send):
    assert limit(send, 0) == {"ok": True, "before": None}
    assert limit(send, 50) == {"ok": True, "before": 0}
    assert limit(send, None) == {"ok": True, "before": 50}
    assert limit(send, 1) == {"ok": True, "before": None}


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, False, "5", [1]])
def test_bad_amount_changes_nothing(send, amount):
    assert limit(send, amount) == refused("bad_amount")
    assert limit(send, None) == {"ok": True, "before": None}


@pytest.mark.parametrize(
    "account, amount, code",
    [
        ("", -1, "bad_name"),
        ("bank", -1, "bad_amount"),
        ("bank", 5, "reserved"),
        ("bank", None, "reserved"),
        ("eve", 5, "unknown_account"),
    ],
)
def test_order_of_errors_when_setting(send, account, amount, code):
    assert limit(send, amount, account) == refused(code)


def test_closed_account_refuses_a_limit(send):
    send("close", "bob")
    assert limit(send, 5, "bob") == refused("closed")


def test_frozen_account_accepts_a_limit(send):
    send("freeze")
    assert limit(send, 0) == {"ok": True, "before": None}
    assert send("withdraw", amount=1) == refused("frozen")


def test_all_ways_out_count_together(send):
    limit(send, 100)
    send("hold", amount=30)
    send("hold", amount=1)
    assert send("withdraw", amount=40)["ok"]
    assert pay(send, 30)["ok"]
    assert send("capture", hold=1)["ok"]
    assert send("withdraw", amount=1) == OVER
    assert pay(send, 1) == OVER
    assert send("capture", hold=2) == OVER
    assert send("holds")["holds"] == [{"hold": 2, "amount": 1}]
    assert send("balance") == {"ok": True, "balance": 900}


def test_money_that_left_before_the_limit_was_set_counts(send):
    send("withdraw", amount=60)
    limit(send, 50)
    assert send("withdraw", amount=1) == OVER
    assert send("deposit", amount=100)["ok"]
    assert send("withdraw", amount=1) == OVER
    limit(send, 61)
    assert send("withdraw", amount=1)["ok"]


def test_each_day_starts_anew(send):
    limit(send, 100)
    send("withdraw", amount=100)
    send("next_day")
    assert send("withdraw", amount=101) == OVER
    assert send("withdraw", amount=100)["ok"]


def test_fees_do_not_count(send):
    send("set_fee", kind="withdraw", rate=1000)
    limit(send, 100)
    assert send("withdraw", amount=50)["ok"]
    assert send("withdraw", amount=50)["ok"]


def test_holds_and_left_ignore_the_daily_limit(send):
    limit(send, 10)
    assert send("available")["available"] == 1000
    assert send("hold", amount=500)["ok"]
    assert send("withdraw", amount=10)["left"] == 490


def test_comes_directly_before_insufficient(send):
    limit(send, 5, "bob")
    assert send("withdraw", "bob", amount=6) == OVER
    assert send("withdraw", "bob", amount=5) == refused("insufficient")
    send("freeze", "bob")
    assert send("withdraw", "bob", amount=6) == refused("frozen")


def test_undo_takes_back_what_left_and_the_day(send):
    limit(send, 100)
    send("withdraw", amount=100)
    send("next_day")
    send("undo")
    assert send("withdraw", amount=1) == OVER
    send("undo")
    assert send("withdraw", amount=100)["ok"]
    assert send("next_day") == {"ok": True, "day": 2, "failed": []}


def test_refused_batch_takes_back_days_and_outflows(send):
    limit(send, 100)
    commands = [
        {"do": "withdraw", "account": "ann", "amount": 100},
        {"do": "next_day"},
        {"do": "withdraw", "account": "ann", "amount": 101},
    ]
    assert send("batch", commands=commands) == {**OVER, "at": 2}
    assert send("withdraw", amount=100)["ok"]
    assert send("next_day") == {"ok": True, "day": 2, "failed": []}
