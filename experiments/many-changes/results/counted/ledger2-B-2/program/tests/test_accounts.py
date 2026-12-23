import pytest

from tests.answers import ok, refused


def test_open_starts_at_zero(send):
    assert send("open", account="ann") == ok()
    assert send("balance", account="ann") == ok(balance=0)


def test_deposit_and_withdraw(send):
    send("open", account="ann")
    assert send("deposit", account="ann", amount=500) == ok(balance=500)
    assert send("withdraw", account="ann", amount=200) == ok(balance=300, left=300)
    assert send("withdraw", account="ann", amount=300) == ok(balance=0, left=0)


def test_cannot_go_below_zero(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=5)
    assert send("withdraw", account="ann", amount=6) == refused("insufficient")
    assert send("balance", account="ann") == ok(balance=5)


def test_name_in_use_keeps_the_account(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=5)
    assert send("open", account=" ann ") == refused("exists")
    assert send("balance", account="ann") == ok(balance=5)


@pytest.mark.parametrize("value", [0, -1, 1.5, 5.0, True, False, "5", None, [], {}])
@pytest.mark.parametrize("do", ["deposit", "withdraw", "transfer"])
def test_bad_amount_comes_before_unknown_account(send, do, value):
    assert send(do, account="nobody", amount=value) == refused("bad_amount")


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["bob", "", "   ", "x" * 13, " ann ", "Ann"])
def test_lookup_takes_the_name_as_written(send, do, name):
    send("open", account="ann")
    assert send(do, account=name, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("given, stored", [
    ("  ann \t", "ann"),
    ("x" * 12, "x" * 12),
    ("  " + "x" * 12 + "  ", "x" * 12),
    ("a b", "a b"),
])
def test_open_stores_the_trimmed_name(send, given, stored):
    assert send("open", account=given) == ok()
    assert send("balance", account=stored) == ok(balance=0)


@pytest.mark.parametrize("name", ["", "   ", "x" * 13])
def test_bad_name(send, name):
    assert send("open", account=name) == refused("bad_name")
    assert send("balance", account=name) == refused("unknown_account")


@pytest.mark.parametrize("do", ["delete", "Open", "", None, 1, [], {}])
def test_unknown_command_comes_first(send, do):
    assert send(do, account="", amount=0) == refused("unknown_command")
