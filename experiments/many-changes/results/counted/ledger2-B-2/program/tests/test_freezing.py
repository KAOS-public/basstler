import pytest

from tests.answers import ok, refused


@pytest.fixture
def bank(send):
    """A bank where ann has 500 and is frozen, and bob has 100."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)
    send("deposit", account="bob", amount=100)
    send("freeze", account="ann")
    return send


def assert_nothing_changed(send):
    assert send("balance", account="ann") == ok(balance=500)
    assert send("balance", account="bob") == ok(balance=100)
    assert len(send("history", account="ann")["entries"]) == 1
    assert len(send("history", account="bob")["entries"]) == 1


@pytest.mark.parametrize("do, values", [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("withdraw", {"account": "ann", "amount": 501}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 501}),
])
def test_money_cannot_be_taken_out(bank, do, values):
    assert bank(do, **values) == refused("frozen")
    assert_nothing_changed(bank)


@pytest.mark.parametrize("do, values, error", [
    ("withdraw", {"account": "ann", "amount": 0}, "bad_amount"),
    ("transfer", {"from": "ann", "to": "eve", "amount": 1}, "unknown_account"),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}, "same_account"),
    ("open", {"account": "ann"}, "exists"),
])
def test_errors_that_come_before_frozen(bank, do, values, error):
    assert bank(do, **values) == refused(error)
    assert_nothing_changed(bank)
    assert bank("withdraw", account="ann", amount=1) == refused("frozen")


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_repeating_is_accepted(bank, do):
    assert bank(do, account="ann") == ok()
    assert bank(do, account="ann") == ok()


def test_one_unfreeze_lifts_the_block(bank):
    bank("freeze", account="ann")
    bank("unfreeze", account="ann")
    assert bank("withdraw", account="ann", amount=1) == ok(balance=499, left=499)


def test_freezing_writes_no_entry_and_uses_no_number(bank):
    bank("unfreeze", account="ann")
    bank("deposit", account="ann", amount=1)
    assert bank("history", account="ann")["entries"][-1]["number"] == 3


def test_money_reaches_a_frozen_account(bank):
    assert bank("deposit", account="ann", amount=1) == ok(balance=501)
    assert bank("transfer", **{"from": "bob", "to": "ann", "amount": 100}) == ok(left=0)
    assert bank("balance", account="ann") == ok(balance=601)


def test_too_little_money_for_a_transfer_to_a_frozen_account(bank):
    move = {"from": "bob", "to": "ann", "amount": 101}
    assert bank("transfer", **move) == refused("insufficient")
    assert_nothing_changed(bank)


def test_undo_takes_back_money_that_reached_a_frozen_account(bank):
    bank("deposit", account="ann", amount=1)
    assert bank("undo") == ok()
    assert_nothing_changed(bank)


def test_others_are_not_affected(bank):
    assert bank("deposit", account="bob", amount=1) == ok(balance=101)


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("name", ["eve", " ann ", "Ann", "", "x" * 13])
def test_unknown_account(bank, do, name):
    assert bank(do, account=name) == refused("unknown_account")
    assert bank("withdraw", account="ann", amount=1) == refused("frozen")
