import pytest

from tests.answers import ok, refused


@pytest.fixture
def limited(send):
    """A bank where ann has 100 and may go down to -300, and bob has nothing."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)
    send("set_limit", account="ann", limit=300)
    return send


def test_answers_the_limit_valid_until_then(send):
    send("open", account="ann")
    assert send("set_limit", account="ann", limit=300) == ok(before=0)
    assert send("set_limit", account="ann", limit=300) == ok(before=300)
    assert send("set_limit", account="ann", limit=0) == ok(before=300)
    assert send("set_limit", account="ann", limit=10**100) == ok(before=0)


def test_withdraw_down_to_the_limit(limited):
    assert limited("withdraw", account="ann", amount=150) == ok(balance=-50, left=250)
    assert limited("withdraw", account="ann", amount=251) == refused("insufficient")
    assert limited("withdraw", account="ann", amount=250) == ok(balance=-300, left=0)
    assert limited("balance", account="ann") == ok(balance=-300)
    assert limited("history", account="ann")["entries"][-1]["balance"] == -300


def test_transfer_uses_the_limit_of_the_source_only(limited):
    move = {"from": "ann", "to": "bob"}
    assert limited("transfer", amount=401, **move) == refused("insufficient")
    assert limited("transfer", amount=400, **move) == ok(left=0)
    assert limited("balance", account="ann") == ok(balance=-300)
    assert limited("transfer", **{"from": "bob", "to": "ann", "amount": 401}) == refused(
        "insufficient"
    )


def test_deposit_into_an_overdrawn_account(limited):
    limited("withdraw", account="ann", amount=200)
    assert limited("deposit", account="ann", amount=1) == ok(balance=-99)


def test_limit_too_low_for_the_balance_is_refused(limited):
    limited("withdraw", account="ann", amount=300)
    assert limited("set_limit", account="ann", limit=199) == refused("insufficient")
    assert limited("set_limit", account="ann", limit=200) == ok(before=300)
    assert limited("withdraw", account="ann", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None, [], {}])
@pytest.mark.parametrize("account", ["ann", "nobody"])
def test_bad_limit_comes_before_unknown_account(limited, account, limit):
    assert limited("set_limit", account=account, limit=limit) == refused("bad_amount")
    assert limited("set_limit", account="ann", limit=300) == ok(before=300)


@pytest.mark.parametrize("name", ["eve", " ann ", "Ann", "", "x" * 13])
def test_unknown_account(limited, name):
    assert limited("set_limit", account=name, limit=0) == refused("unknown_account")


def test_frozen_account_takes_a_limit_but_stays_frozen(limited):
    limited("freeze", account="ann")
    assert limited("set_limit", account="ann", limit=500) == ok(before=300)
    assert limited("withdraw", account="ann", amount=200) == refused("frozen")


def test_refused_open_keeps_the_limit(limited):
    assert limited("open", account="ann") == refused("exists")
    assert limited("set_limit", account="ann", limit=0) == ok(before=300)


def test_writes_no_entry_and_uses_no_number(limited):
    limited("deposit", account="ann", amount=1)
    assert [e["number"] for e in limited("history", account="ann")["entries"]] == [1, 2]
