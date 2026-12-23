import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401
from test_history import entries, entry, history
from test_transfers import balances, funded, transfer  # noqa: F401


def set_limit(bank, limit, account="ann"):
    return bank.handle(command("set_limit", account, limit=limit))


def before(value):
    return {"ok": True, "before": value}


def test_answers_the_limit_valid_until_then(bank):  # noqa: F811
    assert set_limit(bank, 300) == before(0)
    assert set_limit(bank, 50) == before(300)
    assert set_limit(bank, 0) == before(50)
    assert set_limit(bank, 0) == before(0)


def test_withdraw_down_to_the_limit(bank):  # noqa: F811
    set_limit(bank, 300)
    assert bank.handle(command("withdraw", amount=100)) == {
        "ok": True,
        "balance": -100,
        "left": 200,
    }
    assert bank.handle(command("withdraw", amount=201)) == refused("insufficient")
    assert bank.handle(command("withdraw", amount=200)) == {
        "ok": True,
        "balance": -300,
        "left": 0,
    }


def test_transfer_down_to_the_limit(funded):  # noqa: F811
    set_limit(funded, 300)
    assert transfer(funded, amount=601) == refused("insufficient")
    assert transfer(funded, amount=500) == {"ok": True, "left": 100}
    assert balances(funded) == [-200, 500]


def test_limit_belongs_to_one_account(funded):  # noqa: F811
    set_limit(funded, 300)
    assert transfer(funded, "bob", "ann", 1) == refused("insufficient")


def test_deposit_to_a_negative_balance(bank):  # noqa: F811
    set_limit(bank, 300)
    bank.handle(command("withdraw", amount=300))
    assert bank.handle(command("deposit", amount=1)) == {"ok": True, "balance": -299}


def test_limit_too_low_for_the_present_balance(bank):  # noqa: F811
    set_limit(bank, 300)
    bank.handle(command("withdraw", amount=200))
    assert set_limit(bank, 199) == refused("insufficient")
    assert set_limit(bank, 0) == refused("insufficient")
    # The refused commands left the limit as it was.
    assert set_limit(bank, 200) == before(300)
    assert bank.handle(command("withdraw", amount=1)) == refused("insufficient")


def test_setting_a_limit_is_no_change_of_the_balance(funded):  # noqa: F811
    set_limit(funded, 300)
    assert balances(funded) == [300, 0]
    assert history(funded) == entries(entry(1, "deposit", 300, 300))


def test_frozen_account_can_get_a_limit(bank):  # noqa: F811
    assert bank.handle(command("freeze")) == OK
    assert set_limit(bank, 300) == before(0)
    assert bank.handle(command("withdraw", amount=1)) == refused("frozen")
    assert balance(bank) == {"ok": True, "balance": 0}


def test_frozen_account_with_a_negative_balance(bank):  # noqa: F811
    set_limit(bank, 300)
    bank.handle(command("withdraw", amount=200))
    bank.handle(command("freeze"))
    assert set_limit(bank, 199) == refused("insufficient")
    assert set_limit(bank, 200) == before(300)


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_limit(bank, account, limit):  # noqa: F811
    assert set_limit(bank, limit, account) == refused("bad_amount")
    assert set_limit(bank, 0) == before(0)


@pytest.mark.parametrize("name", ["eve", "", " ann "])
def test_limit_of_a_missing_account(bank, name):  # noqa: F811
    assert set_limit(bank, 1, name) == refused("unknown_account")
