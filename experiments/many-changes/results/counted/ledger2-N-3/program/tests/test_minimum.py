import pytest

from test_accounts import ask, refused

from bank import Bank

OK = {"ok": True}


def set_minimum(bank, amount, account="ann"):
    return ask(bank, "set_minimum", account, amount=amount)


def transfer(bank, amount):
    command = {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}
    return bank.answer(command)


@pytest.fixture
def bank():
    """ann has 500 and a minimum of 200; bob has nothing."""
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=500)
    set_minimum(bank, 200)
    return bank


def test_answers_the_minimum_before():
    bank = Bank()
    ask(bank, "open")
    assert set_minimum(bank, 0) == {"ok": True, "before": 0}
    ask(bank, "deposit", amount=9)
    assert set_minimum(bank, 9) == {"ok": True, "before": 0}
    assert set_minimum(bank, 1) == {"ok": True, "before": 9}


@pytest.mark.parametrize("amount", [-1, True, 1.0, "1", None])
def test_bad_amount(bank, amount):
    assert set_minimum(bank, amount, "nobody") == refused("bad_amount")


def test_refused_accounts(bank):
    assert set_minimum(bank, 1, "nobody") == refused("unknown_account")
    assert set_minimum(bank, 0, "bank") == refused("reserved")
    ask(bank, "close", "bob")
    assert set_minimum(bank, 1, "bob") == refused("closed")


def test_minimum_the_account_does_not_have(bank):
    ask(bank, "hold", amount=100)
    assert set_minimum(bank, 401) == refused("insufficient")
    assert set_minimum(bank, 400) == {"ok": True, "before": 200}


def test_only_what_is_above_the_minimum_can_be_taken(bank):
    assert ask(bank, "available") == {"ok": True, "available": 300}
    assert ask(bank, "withdraw", amount=301) == refused("insufficient")
    assert transfer(bank, 301) == refused("insufficient")
    assert ask(bank, "hold", amount=301) == refused("insufficient")
    assert transfer(bank, 300) == {"ok": True, "left": 0}


def test_fee_must_leave_the_minimum_too(bank):
    bank.answer({"do": "set_fee", "kind": "withdraw", "rate": 100})
    assert ask(bank, "withdraw", amount=298) == refused("insufficient")
    assert ask(bank, "withdraw", amount=297) == {"ok": True, "balance": 200, "left": 0}


def test_holds_count_above_the_minimum_and_can_be_captured(bank):
    ask(bank, "hold", amount=300)
    assert ask(bank, "withdraw", amount=1) == refused("insufficient")
    assert bank.answer({"do": "capture", "hold": 1}) == {"ok": True, "left": 0}


def test_credit_limit_does_not_count_until_the_minimum_is_0(bank):
    assert ask(bank, "set_limit", limit=100) == {"ok": True, "before": 0}
    assert ask(bank, "available")["available"] == 300
    set_minimum(bank, 0)
    assert ask(bank, "available")["available"] == 600


def test_minimum_0_is_accepted_below_zero(bank):
    set_minimum(bank, 0)
    ask(bank, "set_limit", limit=100)
    ask(bank, "withdraw", amount=550)
    assert set_minimum(bank, 1) == refused("insufficient")
    assert set_minimum(bank, 0) == {"ok": True, "before": 0}


def test_planned_payment_keeps_the_minimum(bank):
    command = {"do": "schedule", "from": "ann", "to": "bob", "amount": 301, "day": 2}
    bank.answer(command)
    answer = bank.answer({"do": "next_day"})
    assert answer["failed"] == [{"payment": 1, "error": "insufficient"}]


def test_cannot_be_closed(bank):
    assert ask(bank, "close") == refused("not_empty")


def test_moves_with_a_rename(bank):
    ask(bank, "rename", name="anna")
    assert ask(bank, "available", "anna")["available"] == 300
    ask(bank, "open")
    assert set_minimum(bank, 0) == {"ok": True, "before": 0}


def test_undo_and_audit(bank):
    assert ask(bank, "audit")["commands"][-1] == "set_minimum"
    assert ask(bank, "undo") == OK
    assert ask(bank, "available")["available"] == 500
