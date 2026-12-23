import pytest

from bank import Bank
from commands import answer


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    bank = Bank()
    run = lambda do, **fields: answer(bank, {"do": do, **fields})
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=1000)
    return run


def set_fee(run, rate, kind="withdraw"):
    return run("set_fee", kind=kind, rate=rate)


def withdraw(run, amount, name="ann"):
    return run("withdraw", account=name, amount=amount)


def transfer(run, amount, source="ann", target="bob"):
    return run("transfer", amount=amount, to=target, **{"from": source})


def balance(run, name):
    return run("balance", account=name)["balance"]


def changes(run, name):
    entries = run("history", account=name)["entries"]
    return [(e["number"], e["kind"], e["amount"], e["balance"]) for e in entries]


def test_bank_exists_from_the_start(run):
    assert run("balance", account="bank") == ok(balance=0)
    assert run("history", account="bank") == ok(entries=[])
    assert run("open", account=" bank ") == refused("exists")


def test_rates_start_at_zero(run):
    assert withdraw(run, 100) == ok(balance=900, left=900)
    assert transfer(run, 100) == ok(left=800)
    assert balance(run, "bank") == 0
    assert set_fee(run, 1, "withdraw") == ok(before=0)
    assert set_fee(run, 1, "transfer") == ok(before=0)


def test_set_fee_answers_with_the_rate_valid_until_then(run):
    assert set_fee(run, 50) == ok(before=0)
    assert set_fee(run, 0) == ok(before=50)
    assert set_fee(run, 7) == ok(before=0)


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, "5", None])
def test_bad_rate(run, rate):
    assert set_fee(run, rate) == refused("bad_amount")


@pytest.mark.parametrize("kind", ["deposit", "", None, [], {}])
def test_kind_without_a_fee(run, kind):
    assert set_fee(run, 1, kind) == refused("unknown_command")


@pytest.mark.parametrize("amount, fee", [(1, 1), (199, 1), (200, 1), (201, 2)])
def test_fee_is_rounded_up(run, amount, fee):
    set_fee(run, 50)
    left = 1000 - amount - fee
    assert withdraw(run, amount) == ok(balance=left, left=left)
    assert balance(run, "bank") == fee


def test_each_kind_has_its_own_rate(run):
    set_fee(run, 1000, "withdraw")
    set_fee(run, 2000, "transfer")
    assert withdraw(run, 100) == ok(balance=890, left=890)
    assert transfer(run, 100) == ok(left=770)
    assert balance(run, "bob") == 100
    assert balance(run, "bank") == 30


def test_fee_entries_of_a_withdrawal(run):
    set_fee(run, 1000)
    withdraw(run, 100)
    assert changes(run, "ann")[1:] == [
        (2, "withdraw", -100, 900),
        (3, "fee", -10, 890),
    ]
    assert changes(run, "bank") == [(4, "fee", 10, 10)]


def test_fee_entries_follow_those_of_the_transfer(run):
    set_fee(run, 1000, "transfer")
    transfer(run, 100)
    assert changes(run, "ann")[1:] == [
        (2, "transfer", -100, 900),
        (4, "fee", -10, 890),
    ]
    assert changes(run, "bob") == [(3, "transfer", 100, 100)]
    assert changes(run, "bank") == [(5, "fee", 10, 10)]


def test_transfer_to_the_bank_brings_it_amount_and_fee(run):
    set_fee(run, 1000, "transfer")
    transfer(run, 100, target="bank")
    assert changes(run, "bank") == [(3, "transfer", 100, 100), (5, "fee", 10, 110)]


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_amount_and_fee_must_both_be_covered(run, pay):
    set_fee(run, 1000, pay.__name__)
    assert pay(run, 910) == refused("insufficient")
    assert changes(run, "ann") == [(1, "deposit", 1000, 1000)]
    assert changes(run, "bank") == []
    assert pay(run, 909)["ok"]
    assert balance(run, "ann") == 0


def test_fee_may_use_the_limit(run):
    set_fee(run, 1000)
    run("set_limit", account="ann", limit=100)
    assert withdraw(run, 1000) == ok(balance=-100, left=0)


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_frozen_bank_takes_a_fee(run, pay):
    set_fee(run, 1000, pay.__name__)
    run("freeze", account="bank")
    assert pay(run, 100)["ok"]
    assert balance(run, "bank") == 10
    assert balance(run, "ann") == 890


def test_frozen_bank_does_not_matter_without_a_fee(run):
    run("freeze", account="bank")
    assert withdraw(run, 1) == ok(balance=999, left=999)


@pytest.mark.parametrize("kind", ["withdraw", "transfer"])
def test_bank_pays_without_bound_and_without_fee(run, kind):
    set_fee(run, 1000, kind)
    if kind == "withdraw":
        assert withdraw(run, 500, "bank") == ok(balance=-500, left=None)
    else:
        assert transfer(run, 500, source="bank") == ok(left=None)
    assert balance(run, "bank") == -500
    assert [change[1] for change in changes(run, "bank")] == [kind]


def test_bank_below_zero_may_be_given_a_limit(run):
    withdraw(run, 500, "bank")
    assert run("set_limit", account="bank", limit=0) == ok(before=0)
    assert withdraw(run, 1, "bank") == ok(balance=-501, left=None)
