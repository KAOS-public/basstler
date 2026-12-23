import pytest

from tests.answers import ok, refused


@pytest.fixture
def transfer(send):
    """Transfer between accounts of a bank where ann has 500 and bob has 0."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)

    def send_transfer(source, target, amount):
        return send("transfer", **{"from": source, "to": target, "amount": amount})

    return send_transfer


def assert_balances(send, ann, bob):
    assert send("balance", account="ann") == ok(balance=ann)
    assert send("balance", account="bob") == ok(balance=bob)


def test_moves_money_and_answers_what_is_left(send, transfer):
    assert transfer("ann", "bob", 100) == ok(left=400)
    assert_balances(send, 400, 100)
    assert transfer("ann", "bob", 400) == ok(left=0)
    assert_balances(send, 0, 500)


def test_insufficient_moves_nothing(send, transfer):
    assert transfer("ann", "bob", 501) == refused("insufficient")
    assert_balances(send, 500, 0)


@pytest.mark.parametrize("amount", [1, 501])
def test_same_account_comes_before_insufficient(send, transfer, amount):
    assert transfer("ann", "ann", amount) == refused("same_account")
    assert_balances(send, 500, 0)


@pytest.mark.parametrize("source, target", [
    ("eve", "bob"),
    ("ann", "eve"),
    ("eve", "eve"),
    (" ann ", "bob"),
    ("ann", "Bob"),
    ("", "x" * 13),
])
def test_unknown_account_comes_before_other_refusals(send, transfer, source, target):
    assert transfer(source, target, 501) == refused("unknown_account")
    assert_balances(send, 500, 0)


def test_bad_amount_comes_before_same_account(transfer):
    assert transfer("ann", "ann", 0) == refused("bad_amount")
