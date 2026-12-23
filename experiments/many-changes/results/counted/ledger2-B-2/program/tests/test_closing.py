import pytest

from tests.answers import ok, refused


@pytest.fixture
def closed_ann(send):
    """A bank where ann was used and then closed, and bob has 100."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=50)
    send("withdraw", account="ann", amount=50)
    send("deposit", account="bob", amount=100)
    assert send("close", account="ann") == ok()
    return send


def test_closed_account_still_answers_balance_and_history(closed_ann):
    assert closed_ann("balance", account="ann") == ok(balance=0)
    assert len(closed_ann("history", account="ann")["entries"]) == 2


@pytest.mark.parametrize("do, values", [
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
    ("transfer", {"from": "bob", "to": "ann", "amount": 1000}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 5}),
    ("close", {"account": "ann"}),
    ("deposit", {"account": "ann", "amount": 1}),
    ("withdraw", {"account": "ann", "amount": 1}),
])
def test_other_commands_are_refused(closed_ann, do, values):
    assert closed_ann(do, **values) == refused("closed")
    assert closed_ann("balance", account="bob") == ok(balance=100)
    assert closed_ann("audit")["commands"][-1] == "close"


@pytest.mark.parametrize("do, values, error", [
    ("open", {"account": "ann"}, "exists"),
    ("deposit", {"account": "ann", "amount": 0}, "bad_amount"),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}, "same_account"),
    ("transfer", {"from": "ann", "to": "eve", "amount": 1}, "unknown_account"),
])
def test_errors_that_come_before_closed(closed_ann, do, values, error):
    assert closed_ann(do, **values) == refused(error)


def test_closed_comes_before_frozen(send):
    send("open", account="ann")
    send("freeze", account="ann")
    assert send("close", account="ann") == ok()
    assert send("deposit", account="ann", amount=1) == refused("closed")


def test_closed_account_is_not_listed(closed_ann):
    rows = [{"account": "bank", "balance": 0}, {"account": "bob", "balance": 100}]
    assert closed_ann("accounts") == ok(accounts=rows)
    assert closed_ann("accounts", first=1) == ok(accounts=rows[:1])
    assert closed_ann("total") == ok(total=100)


@pytest.mark.parametrize("amount", [1, -1])
def test_balance_must_be_zero(send, amount):
    send("open", account="ann")
    send("set_limit", account="ann", limit=1)
    do = "deposit" if amount > 0 else "withdraw"
    send(do, account="ann", amount=abs(amount))
    send("freeze", account="ann")
    assert send("close", account="ann") == refused("not_empty")
    assert send("unfreeze", account="ann") == ok()


@pytest.mark.parametrize("amount", [0, 5])
def test_bank_cannot_be_closed(send, amount):
    if amount:
        send("deposit", account="bank", amount=amount)
    send("freeze", account="bank")
    assert send("close", account="bank") == refused("reserved")
    assert send("unfreeze", account="bank") == ok()


@pytest.mark.parametrize("name", ["eve", " ann", "Ann", ""])
def test_unknown_account(send, name):
    send("open", account="ann")
    assert send("close", account=name) == refused("unknown_account")
