import pytest
from helpers import OK, refused, transfer


@pytest.fixture
def closed(run):
    """ann is closed after some history; bob is open and holds 100."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=100)
    transfer(run, "ann", "bob", 100)
    assert run("close", account=" ann ") == OK
    return run


def test_closed_account_still_answers_balance_and_history(closed):
    assert closed("balance", account="ann") == {"ok": True, "balance": 0}
    assert len(closed("history", account="ann")["entries"]) == 2


@pytest.mark.parametrize(
    "do, fields",
    [
        ("close", {"account": "ann"}),
        ("deposit", {"account": "ann", "amount": 1}),
        ("withdraw", {"account": "ann", "amount": 1}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
        ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
        ("transfer", {"from": "bob", "to": "ann", "amount": 101}),
        ("freeze", {"account": "ann"}),
        ("unfreeze", {"account": "ann"}),
        ("set_limit", {"account": "ann", "limit": 5}),
    ],
)
def test_other_commands_are_refused(closed, do, fields):
    assert closed(do, **fields) == refused("closed")
    assert closed("balance", account="bob") == {"ok": True, "balance": 100}
    assert closed("audit")["commands"][-1] == "close"


def test_name_stays_taken(closed):
    assert closed("open", account="ann") == refused("exists")


def test_closed_account_is_in_no_list(closed):
    names = [entry["account"] for entry in closed("accounts")["accounts"]]
    assert names == ["bank", "bob"]
    assert closed("accounts", first=1)["accounts"][0]["account"] == "bank"


@pytest.mark.parametrize(
    "source, target, code",
    [
        ("ann", "ann", "same_account"),
        ("ann", "eve", "unknown_account"),
        ("eve", "ann", "unknown_account"),
    ],
)
def test_earlier_errors_come_before_closed(closed, source, target, code):
    assert transfer(closed, source, target, 1) == refused(code)


@pytest.mark.parametrize("frozen_name", ["bob", "bank"])
def test_closed_comes_before_frozen(closed, frozen_name):
    closed("set_fee", kind="transfer", rate=100)
    closed("freeze", account=frozen_name)
    assert transfer(closed, "bob", "ann", 1) == refused("closed")
    assert closed("withdraw", account="ann", amount=1) == refused("closed")


@pytest.mark.parametrize("amount", [5, -5])
def test_only_an_empty_account_can_be_closed(run, amount):
    run("open", account="ann")
    run("set_limit", account="ann", limit=5)
    if amount > 0:
        run("deposit", account="ann", amount=amount)
    else:
        run("withdraw", account="ann", amount=-amount)
    assert run("close", account="ann") == refused("not_empty")
    assert run("balance", account="ann") == {"ok": True, "balance": amount}
    assert "close" not in run("audit")["commands"]
    run("freeze", account="ann")
    assert run("close", account="ann") == refused("not_empty")


def test_frozen_empty_account_can_be_closed(run):
    run("open", account="ann")
    run("freeze", account="ann")
    assert run("close", account="ann") == OK


def test_bank_cannot_be_closed(run):
    assert run("close", account="bank") == refused("reserved")
    run("freeze", account="bank")
    assert run("close", account=" bank ") == refused("reserved")


@pytest.mark.parametrize("name, code", [("eve", "unknown_account"), (" ", "bad_name")])
def test_close_needs_an_existing_account(run, name, code):
    assert run("close", account=name) == refused(code)
