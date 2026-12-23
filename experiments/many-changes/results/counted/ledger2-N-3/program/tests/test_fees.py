import pytest

from test_accounts import ask, balance_of, refused, transfer, withdrawn
from test_history import entry, history, listed

from bank import Bank

OK = {"ok": True}


def set_fee(bank, kind="withdraw", rate=50):
    return bank.answer({"do": "set_fee", "kind": kind, "rate": rate})


def was(before):
    return {"ok": True, "before": before}


@pytest.fixture
def bank():
    """ann has 1000, bob has nothing; both fees are 10 percent."""
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=1000)
    set_fee(bank, "withdraw", 1000)
    set_fee(bank, "transfer", 1000)
    return bank


def test_bank_exists_from_the_start():
    bank = Bank()
    assert ask(bank, "balance", "bank") == balance_of(0)
    assert history(bank, "bank") == listed()
    assert ask(bank, "open", " bank ") == refused("exists")


def test_fees_are_zero_at_the_start_and_set_separately():
    bank = Bank()
    assert set_fee(bank, "withdraw", 50) == was(0)
    assert set_fee(bank, "transfer", 70) == was(0)
    assert set_fee(bank, "withdraw", 0) == was(50)
    assert set_fee(bank, "transfer", 0) == was(70)


@pytest.mark.parametrize("rate", [-1, 1.5, True, "5", None, [1]])
def test_bad_rate(bank, rate):
    assert set_fee(bank, "withdraw", rate) == refused("bad_amount")
    assert set_fee(bank, "withdraw", 0) == was(1000)


@pytest.mark.parametrize("kind", ["deposit", "", None, ["withdraw"]])
def test_other_kinds_have_no_fee(bank, kind):
    assert set_fee(bank, kind, -1) == refused("unknown_command")


def test_set_fee_is_audited(bank):
    commands = bank.answer({"do": "audit"})["commands"]
    assert commands[-2:] == ["set_fee", "set_fee"]


def test_withdraw_pays_the_fee(bank):
    assert ask(bank, "withdraw", amount=100) == withdrawn(890)
    assert history(bank)["entries"][1:] == [
        entry(2, "withdraw", -100, 900),
        entry(3, "fee", -10, 890),
    ]
    assert history(bank, "bank") == listed(entry(4, "fee", 10, 10))


def test_transfer_pays_the_fee(bank):
    assert transfer(bank, amount=100) == {"ok": True, "left": 890}
    assert ask(bank, "balance", "bob") == balance_of(100)
    assert history(bank)["entries"][1:] == [
        entry(2, "transfer", -100, 900),
        entry(4, "fee", -10, 890),
    ]
    assert history(bank, "bank") == listed(entry(5, "fee", 10, 10))


def test_transfer_to_bank_records_the_fee_after_it(bank):
    transfer(bank, target="bank", amount=100)
    assert history(bank, "bank") == listed(
        entry(3, "transfer", 100, 100),
        entry(5, "fee", 10, 110),
    )


@pytest.mark.parametrize("rate, fee", [(1, 1), (50, 1), (101, 2), (20000, 200)])
def test_fee_is_rounded_up(bank, rate, fee):
    set_fee(bank, "withdraw", rate)
    assert ask(bank, "withdraw", amount=100) == withdrawn(900 - fee)


@pytest.mark.parametrize("do", ["withdraw", "transfer"])
def test_amount_and_fee_must_be_covered(bank, do):
    command = {"do": do, "account": "ann", "from": "ann", "to": "bob"}
    before = history(bank)
    assert bank.answer({**command, "amount": 910}) == refused("insufficient")
    assert history(bank) == before
    assert ask(bank, "balance", "bank") == balance_of(0)
    assert bank.answer({**command, "amount": 909})["left"] == 0


def test_fee_may_use_the_credit_limit(bank):
    ask(bank, "set_limit", limit=100)
    assert ask(bank, "withdraw", amount=1000) == {
        "ok": True,
        "balance": -100,
        "left": 0,
    }


def test_bank_pays_no_fee_and_never_runs_out(bank):
    assert ask(bank, "withdraw", "bank", amount=50) == {
        "ok": True,
        "balance": -50,
        "left": None,
    }
    assert transfer(bank, "bank", "bob", 500) == {"ok": True, "left": None}
    assert ask(bank, "balance", "bank") == balance_of(-550)
    kinds = [e["kind"] for e in history(bank, "bank")["entries"]]
    assert kinds == ["withdraw", "transfer"]


def test_no_limit_is_too_low_for_bank(bank):
    ask(bank, "withdraw", "bank", amount=50)
    assert ask(bank, "set_limit", "bank", limit=0) == was(0)
    assert ask(bank, "withdraw", "bank", amount=1)["balance"] == -51


def test_frozen_bank_still_receives_fees(bank):
    assert ask(bank, "freeze", "bank") == OK
    assert ask(bank, "withdraw", amount=100)["ok"]
    assert ask(bank, "balance", "bank")["balance"] > 0
    assert ask(bank, "withdraw", "bank", amount=1) == refused("frozen")
