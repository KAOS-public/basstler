import pytest

from bank import Bank
from test_bank import accepted, refused, run, transfer
from test_history import entry, history

HALF = 5000


def set_fee(bank, rate, kind="withdraw"):
    return bank.handle({"do": "set_fee", "kind": kind, "rate": rate})


def balance_of(bank, name):
    return run(bank, "balance", name)["balance"]


def all_balances(bank):
    return [balance_of(bank, name) for name in ("ann", "bob", "bank")]


def test_bank_exists_from_the_start():
    bank = Bank()
    assert run(bank, "balance", "bank") == accepted(balance=0)
    assert history(bank, "bank") == accepted(entries=[])
    assert run(bank, "open", " bank ") == refused("exists")
    assert bank.handle({"do": "audit"}) == accepted(commands=[])


def test_bank_can_go_below_zero_and_has_no_end_of_money(two_accounts):
    set_fee(two_accounts, HALF)
    set_fee(two_accounts, HALF, "transfer")
    answer = run(two_accounts, "withdraw", "bank", amount=500)
    assert answer == accepted(balance=-500, left=None)
    assert transfer(two_accounts, "bank", "bob", 40) == accepted(left=None)
    assert all_balances(two_accounts) == [100, 40, -540]


@pytest.mark.parametrize("limit", [0, 10])
def test_limit_of_a_bank_below_zero_can_be_set(bank, limit):
    run(bank, "withdraw", "bank", amount=500)
    assert run(bank, "set_limit", "bank", limit=limit) == accepted(before=0)


def test_set_fee_answers_the_rate_valid_until_then(bank):
    assert set_fee(bank, 50) == accepted(before=0)
    assert set_fee(bank, 7, "transfer") == accepted(before=0)
    assert set_fee(bank, 0) == accepted(before=50)
    assert set_fee(bank, 0, "transfer") == accepted(before=7)
    assert bank.handle({"do": "audit"})["commands"][-1] == "set_fee"


@pytest.mark.parametrize("rate", [-1, 1.5, 50.0, True, "5", None])
def test_bad_rate_changes_nothing(bank, rate):
    assert set_fee(bank, rate) == refused("bad_amount")
    assert set_fee(bank, 0) == accepted(before=0)


@pytest.mark.parametrize("kind", ["deposit", "fee", "", None, ["withdraw"]])
def test_unknown_kind_wins_over_bad_rate(bank, kind):
    assert set_fee(bank, -1, kind) == refused("unknown_command")


@pytest.mark.parametrize(
    "rate, amount, fee",
    [(50, 1, 1), (50, 200, 1), (50, 201, 2), (10_000, 3, 3), (20_000, 3, 6)],
)
def test_fee_is_rounded_up(rate, amount, fee):
    bank = Bank()
    run(bank, "open")
    run(bank, "deposit", amount=1000)
    set_fee(bank, rate)
    left = 1000 - amount - fee
    assert run(bank, "withdraw", amount=amount) == accepted(balance=left, left=left)
    assert balance_of(bank, "bank") == fee


def test_fee_of_a_huge_amount_is_exact(bank):
    amount = 10**30 + 1
    run(bank, "deposit", amount=2 * amount)
    set_fee(bank, 1)
    run(bank, "withdraw", amount=amount)
    assert balance_of(bank, "bank") == 10**26 + 1


def test_each_kind_has_its_own_rate(two_accounts):
    set_fee(two_accounts, HALF)
    assert transfer(two_accounts, amount=10) == accepted(left=90)
    set_fee(two_accounts, 1000, "transfer")
    assert transfer(two_accounts, amount=10) == accepted(left=79)
    assert run(two_accounts, "withdraw", amount=10) == accepted(balance=64, left=64)
    assert all_balances(two_accounts) == [64, 20, 6]


def test_deposit_has_no_fee(bank):
    set_fee(bank, HALF)
    set_fee(bank, HALF, "transfer")
    assert run(bank, "deposit", amount=10) == accepted(balance=110)


def test_fee_is_recorded_after_the_command(two_accounts):
    set_fee(two_accounts, HALF, "transfer")
    transfer(two_accounts, amount=40)
    assert history(two_accounts)["entries"][1:] == [
        entry(2, "transfer", -40, 60),
        entry(4, "fee", -20, 40),
    ]
    assert history(two_accounts, "bob")["entries"] == [entry(3, "transfer", 40, 40)]
    assert history(two_accounts, "bank")["entries"] == [entry(5, "fee", 20, 20)]


def test_transfer_to_bank_pays_the_fee_too(bank):
    set_fee(bank, HALF, "transfer")
    assert transfer(bank, target="bank", amount=40) == accepted(left=40)
    assert history(bank, "bank")["entries"] == [
        entry(3, "transfer", 40, 40),
        entry(5, "fee", 20, 60),
    ]


@pytest.mark.parametrize("credit, amount", [(0, 66), (50, 100)])
def test_money_must_cover_amount_and_fee_together(two_accounts, credit, amount):
    run(two_accounts, "set_limit", limit=credit)
    set_fee(two_accounts, HALF)
    set_fee(two_accounts, HALF, "transfer")
    before = history(two_accounts)
    too_much = amount + 1
    assert run(two_accounts, "withdraw", amount=too_much) == refused("insufficient")
    assert transfer(two_accounts, amount=too_much) == refused("insufficient")
    assert history(two_accounts) == before
    assert all_balances(two_accounts) == [100, 0, 0]
    assert run(two_accounts, "withdraw", amount=amount)["ok"]


def test_frozen_bank_still_gets_fees(two_accounts):
    set_fee(two_accounts, HALF)
    set_fee(two_accounts, HALF, "transfer")
    run(two_accounts, "freeze", "bank")
    assert run(two_accounts, "withdraw", amount=10)["ok"]
    assert transfer(two_accounts, amount=10)["ok"]
    assert all_balances(two_accounts) == [70, 10, 10]


def test_frozen_bank_does_not_stop_commands_without_fee(bank):
    run(bank, "freeze", "bank")
    assert run(bank, "withdraw", amount=10) == accepted(balance=90, left=90)
