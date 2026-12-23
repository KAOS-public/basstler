import pytest

from test_accounts import ask, balance_of, refused, transfer

from bank import Bank

OK = {"ok": True}


def set_limit(bank, limit, account="ann"):
    return ask(bank, "set_limit", account, limit=limit)


def was(before):
    return {"ok": True, "before": before}


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    return bank


def test_answers_the_limit_valid_until_then(bank):
    assert set_limit(bank, 300) == was(0)
    assert set_limit(bank, 50) == was(300)
    assert set_limit(bank, 0) == was(50)
    assert set_limit(bank, 0) == was(0)


def test_withdraw_down_to_the_limit(bank):
    set_limit(bank, 300)
    assert ask(bank, "withdraw", amount=100) == {
        "ok": True,
        "balance": -100,
        "left": 200,
    }
    assert ask(bank, "withdraw", amount=201) == refused("insufficient")
    assert ask(bank, "withdraw", amount=200) == {
        "ok": True,
        "balance": -300,
        "left": 0,
    }


def test_transfer_down_to_the_limit(bank):
    ask(bank, "deposit", amount=10)
    set_limit(bank, 300)
    assert transfer(bank, amount=311) == refused("insufficient")
    assert transfer(bank, amount=310) == {"ok": True, "left": 0}
    assert ask(bank, "balance") == balance_of(-300)
    assert ask(bank, "balance", "bob") == balance_of(310)


def test_limit_belongs_to_one_account(bank):
    set_limit(bank, 300)
    assert ask(bank, "withdraw", "bob", amount=1) == refused("insufficient")


def test_limit_cannot_leave_the_balance_too_low(bank):
    set_limit(bank, 300)
    ask(bank, "withdraw", amount=100)
    assert set_limit(bank, 99) == refused("insufficient")
    assert set_limit(bank, 100) == was(300)
    assert ask(bank, "withdraw", amount=1) == refused("insufficient")


def test_deposit_into_a_negative_balance(bank):
    set_limit(bank, 300)
    ask(bank, "withdraw", amount=100)
    assert ask(bank, "deposit", amount=40) == balance_of(-60)


def test_setting_a_limit_records_nothing(bank):
    set_limit(bank, 300)
    assert ask(bank, "history") == {"ok": True, "entries": []}


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None, [1]])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_limit(bank, limit, account):
    assert set_limit(bank, limit, account) == refused("bad_amount")
    assert set_limit(bank, 0) == was(0)


@pytest.mark.parametrize("name", ["eve", " ann ", "", "a" * 13])
def test_unknown_account(bank, name):
    assert set_limit(bank, 1, name) == refused("unknown_account")


def test_frozen_account_can_get_a_limit(bank):
    assert ask(bank, "freeze") == OK
    assert set_limit(bank, 300) == was(0)
    assert ask(bank, "withdraw", amount=301) == refused("frozen")


def test_frozen_account_still_refuses_a_too_low_limit(bank):
    set_limit(bank, 300)
    ask(bank, "withdraw", amount=100)
    ask(bank, "freeze")
    assert set_limit(bank, 0) == refused("insufficient")
