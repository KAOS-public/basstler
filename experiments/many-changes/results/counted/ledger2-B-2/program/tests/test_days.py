import pytest

from tests.answers import ok, refused


@pytest.fixture
def funded(send):
    """ann has 1000, bob has nothing."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=1000)
    return send


def limit(send, amount, account="ann"):
    return send("set_daily_limit", account=account, amount=amount)


def withdraw(send, amount):
    return send("withdraw", account="ann", amount=amount)


def test_days_are_counted_from_one(send):
    assert send("next_day") == ok(day=2, failed=[])
    assert send("next_day") == ok(day=3, failed=[])
    assert send("audit") == ok(commands=["next_day", "next_day"])
    assert send("undo") == ok()
    assert send("next_day") == ok(day=3, failed=[])


def test_entries_carry_their_day(funded):
    funded("next_day")
    withdraw(funded, 1)
    entries = funded("history", account="ann")["entries"]
    assert [entry["day"] for entry in entries] == [1, 2]


def test_answers_the_limit_until_then(funded):
    assert limit(funded, 0) == ok(before=None)
    assert limit(funded, None) == ok(before=0)
    assert limit(funded, 5) == ok(before=None)


@pytest.mark.parametrize("amount", [-1, True, 1.0, "1", []])
def test_bad_amount(send, amount):
    assert limit(send, amount, "eve") == refused("bad_amount")


def test_refusals(funded):
    assert limit(funded, 1, "eve") == refused("unknown_account")
    assert limit(funded, 1, "bank") == refused("reserved")
    funded("close", account="bob")
    assert limit(funded, 1, "bob") == refused("closed")


def test_works_on_a_frozen_account(funded):
    funded("freeze", account="ann")
    assert limit(funded, 1) == ok(before=None)
    assert withdraw(funded, 2) == refused("frozen")


def test_limit_is_for_each_day(funded):
    limit(funded, 100)
    assert withdraw(funded, 60)["ok"]
    assert withdraw(funded, 41) == refused("over_daily_limit")
    assert withdraw(funded, 40) == ok(balance=900, left=900)
    funded("next_day")
    assert withdraw(funded, 100)["ok"]


def test_counts_what_left_before_the_limit_was_set(funded):
    withdraw(funded, 50)
    funded("transfer", **{"from": "ann", "to": "bob", "amount": 50})
    funded("hold", account="ann", amount=10)
    funded("capture", hold=1)
    limit(funded, 110)
    assert withdraw(funded, 1) == refused("over_daily_limit")


def test_money_coming_in_does_not_make_room(funded):
    limit(funded, 10)
    withdraw(funded, 10)
    funded("deposit", account="ann", amount=10)
    assert withdraw(funded, 1) == refused("over_daily_limit")


def test_fees_do_not_count(funded):
    funded("set_fee", kind="withdraw", rate=1000)
    limit(funded, 100)
    assert withdraw(funded, 50)["ok"]
    assert withdraw(funded, 50)["ok"]


def test_comes_before_insufficient(funded):
    limit(funded, 10)
    assert withdraw(funded, 5000) == refused("over_daily_limit")
    transfer = {"from": "ann", "to": "bob", "amount": 5000}
    assert funded("transfer", **transfer) == refused("over_daily_limit")


def test_hold_is_free_but_capture_is_limited(funded):
    limit(funded, 10)
    assert funded("hold", account="ann", amount=20) == ok(hold=1)
    assert funded("capture", hold=1) == refused("over_daily_limit")
    assert funded("holds", account="ann") == ok(holds=[{"hold": 1, "amount": 20}])
    limit(funded, 20)
    assert funded("capture", hold=1) == ok(left=980)


def test_undo_and_refused_batch_give_the_room_back(funded):
    limit(funded, 10)
    withdraw(funded, 10)
    funded("undo")
    one = {"do": "withdraw", "account": "ann", "amount": 10}
    assert funded("batch", commands=[one, one]) == {
        "ok": False, "error": "over_daily_limit", "at": 1,
    }
    assert withdraw(funded, 10)["ok"]


def test_next_day_in_a_batch(funded):
    limit(funded, 10)
    one = {"do": "withdraw", "account": "ann", "amount": 10}
    assert funded("batch", commands=[one, {"do": "next_day"}, one])["ok"]
