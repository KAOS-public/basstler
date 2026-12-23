import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401
from test_limits import before, set_limit
from test_transfers import balances, funded, transfer  # noqa: F401


def set_minimum(bank, amount, account="ann"):
    return bank.handle(command("set_minimum", account, amount=amount))


def available(bank, account="ann"):
    return bank.handle(command("available", account))["available"]


def withdraw(bank, amount):
    return bank.handle(command("withdraw", amount=amount))


def test_answers_the_minimum_valid_until_then(funded):  # noqa: F811
    assert set_minimum(funded, 200) == before(0)
    assert set_minimum(funded, 300) == before(200)
    assert set_minimum(funded, 0) == before(300)


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, "5", None])
@pytest.mark.parametrize("account", ["ann", "eve", "bank"])
def test_bad_amount(bank, account, amount):  # noqa: F811
    assert set_minimum(bank, amount, account) == refused("bad_amount")


def test_missing_account(bank):  # noqa: F811
    assert set_minimum(bank, 0, "eve") == refused("unknown_account")


@pytest.mark.parametrize("amount", [0, 5])
def test_reserved_for_bank(bank, amount):  # noqa: F811
    bank.handle(command("set_owner", "bank", owner="x"))
    assert set_minimum(bank, amount, "bank") == refused("reserved")


def test_closed_account(bank):  # noqa: F811
    bank.handle(command("close"))
    assert set_minimum(bank, 1) == refused("closed")


def test_needs_the_owner(funded):  # noqa: F811
    funded.handle(command("set_owner", owner="x"))
    assert set_minimum(funded, 1000) == refused("not_allowed")
    owned = command("set_minimum", amount=100, by="x")
    assert funded.handle(owned) == before(0)


def test_minimum_the_account_does_not_have(funded):  # noqa: F811
    set_limit(funded, 500)
    funded.handle(command("hold", amount=100))
    assert set_minimum(funded, 201) == refused("insufficient")
    assert set_minimum(funded, 200) == before(0)


def test_minimum_of_0_below_zero(bank):  # noqa: F811
    set_limit(bank, 300)
    withdraw(bank, 100)
    assert set_minimum(bank, 0) == before(0)
    assert set_minimum(bank, 1) == refused("insufficient")


def test_minimum_stays_and_limit_does_not_count(funded):  # noqa: F811
    set_limit(funded, 500)
    set_minimum(funded, 200)
    assert available(funded) == 100
    assert withdraw(funded, 101) == refused("insufficient")
    assert transfer(funded, amount=101) == refused("insufficient")
    assert funded.handle(command("hold", amount=101)) == refused("insufficient")
    assert transfer(funded, amount=100) == {"ok": True, "left": 0}
    assert set_limit(funded, 0) == before(500)
    set_limit(funded, 500)
    set_minimum(funded, 0)
    assert available(funded) == 700


def test_fee_has_to_leave_the_minimum(funded):  # noqa: F811
    funded.handle({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    set_minimum(funded, 200)
    assert withdraw(funded, 91) == refused("insufficient")
    assert withdraw(funded, 90) == {"ok": True, "balance": 201, "left": 1}


def test_capture_of_a_hold(funded):  # noqa: F811
    number = funded.handle(command("hold", amount=100))["hold"]
    set_minimum(funded, 200)
    assert funded.handle({"do": "capture", "hold": number}) == {"ok": True, "left": 0}


def test_planned_payment_has_to_leave_the_minimum(funded):  # noqa: F811
    planned = {"do": "schedule", "from": "ann", "to": "bob", "amount": 101, "day": 2}
    funded.handle(planned)
    set_minimum(funded, 200)
    answer = funded.handle({"do": "next_day"})
    assert answer["failed"] == [{"payment": 1, "error": "insufficient"}]
    assert balances(funded) == [300, 0]


def test_frozen_account(funded):  # noqa: F811
    funded.handle(command("freeze"))
    assert set_minimum(funded, 301) == refused("insufficient")
    assert set_minimum(funded, 300) == before(0)


def test_cannot_be_closed(funded):  # noqa: F811
    set_minimum(funded, 300)
    assert funded.handle(command("close")) == refused("not_empty")


def test_follows_a_renamed_account(funded):  # noqa: F811
    set_minimum(funded, 200)
    assert funded.handle(command("rename", name="eve")) == OK
    assert available(funded, "eve") == 100


def test_undo(funded):  # noqa: F811
    set_minimum(funded, 200)
    funded.handle({"do": "undo"})
    assert available(funded) == 300


def test_refused_batch_takes_the_minimum_back(funded):  # noqa: F811
    commands = [
        command("set_minimum", amount=200),
        command("withdraw", amount=101),
    ]
    answer = funded.handle({"do": "batch", "commands": commands})
    assert answer == {**refused("insufficient"), "at": 1}
    assert available(funded) == 300
    assert balance(funded) == {"ok": True, "balance": 300}
