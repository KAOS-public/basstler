import pytest

from test_accounts import OK, Bank, balance, bank, command, refused  # noqa: F401
from test_history import entries, entry, history
from test_limits import before, set_limit
from test_transfers import balances, funded, transfer  # noqa: F401


def set_fee(bank, kind, rate):
    return bank.handle({"do": "set_fee", "kind": kind, "rate": rate})


@pytest.fixture
def charging(funded):  # noqa: F811
    """Both fees are 10 percent; ann has 300."""
    assert set_fee(funded, "withdraw", 1000) == before(0)
    assert set_fee(funded, "transfer", 1000) == before(0)
    return funded


def withdraw(bank, amount, account="ann"):
    return bank.handle(command("withdraw", account, amount=amount))


def test_bank_exists_from_the_start():
    new = Bank()
    assert balance(new, "bank") == {"ok": True, "balance": 0}
    assert history(new, "bank") == entries()
    assert new.handle(command("open", " bank ")) == refused("exists")


def test_bank_can_go_below_zero_without_limit(funded):  # noqa: F811
    amount = 10**30
    assert withdraw(funded, amount, "bank") == {
        "ok": True,
        "balance": -amount,
        "left": None,
    }
    assert transfer(funded, "bank", "ann", 5) == {"ok": True, "left": None}
    assert balance(funded, "bank")["balance"] == -amount - 5


def test_limit_does_not_hold_for_bank():
    new = Bank()
    withdraw(new, 100, "bank")
    assert set_limit(new, 0, "bank") == before(0)
    assert set_limit(new, 50, "bank") == before(0)
    assert withdraw(new, 100, "bank")["ok"] is True


def test_rates_answer_the_rate_until_then_and_are_separate():
    new = Bank()
    assert set_fee(new, "withdraw", 50) == before(0)
    assert set_fee(new, "transfer", 70) == before(0)
    assert set_fee(new, "withdraw", 0) == before(50)
    assert set_fee(new, "transfer", 0) == before(70)


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, "5", None])
def test_bad_rate(rate):
    new = Bank()
    assert set_fee(new, "withdraw", rate) == refused("bad_amount")
    assert set_fee(new, "withdraw", 0) == before(0)


@pytest.mark.parametrize("kind", ["deposit", "fee", "", None, ["withdraw"], {}])
def test_kind_without_a_fee(kind):
    assert set_fee(Bank(), kind, -1) == refused("unknown_command")


def test_set_fee_is_audited():
    new = Bank()
    set_fee(new, "withdraw", 1)
    assert new.handle({"do": "audit"}) == {"ok": True, "commands": ["set_fee"]}


def test_withdraw_takes_the_fee(charging):
    assert withdraw(charging, 100) == {"ok": True, "balance": 190, "left": 190}
    assert history(charging)["entries"][1:] == [
        entry(2, "withdraw", -100, 200),
        entry(3, "fee", -10, 190),
    ]
    assert history(charging, "bank") == entries(entry(4, "fee", 10, 10))


def test_transfer_takes_the_fee_from_the_source(charging):
    assert transfer(charging) == {"ok": True, "left": 190}
    assert balances(charging) == [190, 100]
    assert history(charging)["entries"][1:] == [
        entry(2, "transfer", -100, 200),
        entry(4, "fee", -10, 190),
    ]
    assert history(charging, "bob") == entries(entry(3, "transfer", 100, 100))
    assert history(charging, "bank") == entries(entry(5, "fee", 10, 10))


def test_transfer_to_bank(charging):
    assert transfer(charging, target="bank") == {"ok": True, "left": 190}
    assert history(charging, "bank") == entries(
        entry(3, "transfer", 100, 100), entry(5, "fee", 10, 110)
    )


def test_no_fee_when_money_leaves_bank(charging):
    assert transfer(charging, "bank", "ann") == {"ok": True, "left": None}
    assert withdraw(charging, 100, "bank")["balance"] == -200
    assert [e["kind"] for e in history(charging, "bank")["entries"]] == [
        "transfer",
        "withdraw",
    ]


def test_deposit_has_no_fee(charging):
    charging.handle(command("deposit", amount=100))
    assert balances(charging) == [400, 0]


@pytest.mark.parametrize(
    "rate, amount, fee",
    [(50, 1, 1), (50, 200, 1), (50, 201, 2), (1, 10_000, 1), (20_000, 3, 6)],
)
def test_fee_is_rounded_up(bank, rate, amount, fee):  # noqa: F811
    set_fee(bank, "withdraw", rate)
    set_limit(bank, 100_000)
    assert withdraw(bank, amount)["balance"] == -amount - fee


def test_fee_of_a_large_amount_is_exact():
    new = Bank()
    set_fee(new, "withdraw", 1)
    new.handle(command("open"))
    set_limit(new, 10**31)
    amount = 10**30 + 1
    assert withdraw(new, amount)["balance"] == -amount - 10**26 - 1


@pytest.mark.parametrize("take", [withdraw, lambda b, a: transfer(b, amount=a)])
def test_amount_and_fee_must_both_be_covered(charging, take):
    # 273 and its fee of 28 are one cent too much.
    assert take(charging, 273) == refused("insufficient")
    assert balances(charging) == [300, 0]
    assert history(charging, "bank") == entries()
    assert take(charging, 272)["ok"] is True
    assert balance(charging)["balance"] == 0


def test_fee_counts_against_the_limit(charging):
    set_limit(charging, 30)
    assert withdraw(charging, 300) == {"ok": True, "balance": -30, "left": 0}


def test_frozen_bank_receives_fees(charging):
    charging.handle(command("freeze", "bank"))
    assert withdraw(charging, 100)["ok"] is True
    assert transfer(charging)["ok"] is True
    assert balance(charging, "bank")["balance"] == 20


def test_frozen_bank_cannot_pay():
    new = Bank()
    new.handle(command("freeze", "bank"))
    assert withdraw(new, 1, "bank") == refused("frozen")
