import pytest
from helpers import entries, refused, transfer


def set_fee(run, kind, rate):
    return run("set_fee", kind=kind, rate=rate)


def balances(run, *names):
    return [run("balance", account=name)["balance"] for name in names]


@pytest.fixture
def pair(run):
    """ann holds 1000, bob nothing; both fees are 1 percent."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=1000)
    set_fee(run, "withdraw", 100)
    set_fee(run, "transfer", 100)
    return run


def test_bank_exists_from_the_start(run):
    assert balances(run, "bank") == [0]
    assert entries(run, "bank") == []
    assert run("open", account=" bank ") == refused("exists")


def test_bank_has_no_end_of_money(run):
    run("open", account="ann")
    reply = run("withdraw", account="bank", amount=10**20)
    assert reply == {"ok": True, "balance": -(10**20), "left": None}
    assert transfer(run, "bank", "ann", 5) == {"ok": True, "left": None}
    assert balances(run, "ann") == [5]


def test_no_limit_is_too_low_for_bank(run):
    run("withdraw", account="bank", amount=50)
    reply = run("set_limit", account="bank", limit=0)
    assert reply == {"ok": True, "before": 0}
    assert run("withdraw", account="bank", amount=1)["left"] is None


def test_set_fee_answers_with_the_rate_until_then(run):
    assert set_fee(run, "withdraw", 50) == {"ok": True, "before": 0}
    assert set_fee(run, " withdraw ", 0) == {"ok": True, "before": 50}
    assert set_fee(run, "transfer", 20000) == {"ok": True, "before": 0}
    assert run("audit")["commands"] == ["set_fee"] * 3


@pytest.mark.parametrize("rate", [-1, 1.0, True, "1", None])
def test_bad_rate(run, rate):
    assert set_fee(run, "withdraw", rate) == refused("bad_amount")


@pytest.mark.parametrize(
    "kind, code",
    [
        (" ", "bad_name"),
        ("a" * 13, "bad_name"),
        ("deposit", "unknown_command"),
        ("fee", "unknown_command"),
    ],
)
def test_bad_kind_comes_before_bad_rate(run, kind, code):
    assert set_fee(run, kind, -1) == refused(code)


def test_withdraw_pays_the_fee(pair):
    reply = pair("withdraw", account="ann", amount=200)
    assert reply == {"ok": True, "balance": 798, "left": 798}
    assert entries(pair, "ann")[1:] == [
        (2, "withdraw", -200, 800),
        (3, "fee", -2, 798),
    ]
    assert entries(pair, "bank") == [(4, "fee", 2, 2)]


def test_transfer_records_the_fee_after_its_own_entries(pair):
    assert transfer(pair, "ann", "bob", 200) == {"ok": True, "left": 798}
    assert entries(pair, "ann")[1:] == [
        (2, "transfer", -200, 800),
        (4, "fee", -2, 798),
    ]
    assert entries(pair, "bob") == [(3, "transfer", 200, 200)]
    assert entries(pair, "bank") == [(5, "fee", 2, 2)]


def test_transfer_to_bank_pays_the_fee(pair):
    assert transfer(pair, "ann", "bank", 100)["ok"]
    assert entries(pair, "bank") == [(3, "transfer", 100, 100), (5, "fee", 1, 101)]


def test_each_command_has_its_own_rate(pair):
    set_fee(pair, "transfer", 0)
    assert transfer(pair, "ann", "bob", 100) == {"ok": True, "left": 900}
    assert pair("withdraw", account="ann", amount=100)["balance"] == 799


@pytest.mark.parametrize("amount, fee", [(1, 1), (100, 1), (101, 2)])
def test_fee_is_rounded_up(pair, amount, fee):
    reply = pair("withdraw", account="ann", amount=amount)
    assert reply["balance"] == 1000 - amount - fee


def test_no_fee_when_money_leaves_bank(pair):
    pair("withdraw", account="bank", amount=100)
    transfer(pair, "bank", "bob", 100)
    assert balances(pair, "bank", "bob") == [-200, 100]
    assert [e[1] for e in entries(pair, "bank")] == ["withdraw", "transfer"]


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann"}),
        ("transfer", {"from": "ann", "to": "bob"}),
    ],
)
def test_money_must_cover_amount_and_fee(pair, do, fields):
    assert pair(do, amount=991, **fields) == refused("insufficient")
    assert balances(pair, "ann", "bob", "bank") == [1000, 0, 0]
    assert pair(do, amount=990, **fields)["left"] == 0


def test_credit_can_pay_the_fee(pair):
    pair("set_limit", account="ann", limit=10)
    assert pair("withdraw", account="ann", amount=1000)["balance"] == -10


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann", "amount": 100}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 100}),
    ],
)
def test_frozen_bank_still_collects_the_fee(pair, do, fields):
    pair("freeze", account="bank")
    assert pair(do, **fields)["ok"]
    assert balances(pair, "ann", "bank") == [899, 1]


def test_withdraw_from_unknown_account_with_a_fee(pair):
    reply = pair("withdraw", account="eve", amount=1)
    assert reply == refused("unknown_account")
