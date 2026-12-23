import pytest

from tests.answers import ok, refused

MOVE = {"from": "ann", "to": "bob"}


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": 1}


@pytest.fixture
def paying(send):
    """A bank where ann has 1000, bob has nothing and both fees are 1 percent."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=1000)
    send("set_fee", kind="withdraw", rate=100)
    send("set_fee", kind="transfer", rate=100)
    return send


def balances(send):
    return [send("balance", account=name)["balance"] for name in ("ann", "bob", "bank")]


def test_bank_exists_from_the_start(send):
    assert send("balance", account="bank") == ok(balance=0)
    assert send("history", account="bank") == ok(entries=[])
    assert send("audit") == ok(commands=[])
    assert send("open", account=" bank ") == refused("exists")
    assert send("open", account="Bank") == ok()


def test_bank_never_runs_short_and_pays_no_fee(paying):
    assert paying("withdraw", account="bank", amount=10**30) == ok(balance=-(10**30), left=None)
    move = {"from": "bank", "to": "bob", "amount": 100}
    assert paying("transfer", **move) == ok(left=None)
    assert paying("balance", account="bank") == ok(balance=-(10**30) - 100)
    kinds = [e["kind"] for e in paying("history", account="bank")["entries"]]
    assert kinds == ["withdraw", "transfer"]


def test_limit_of_bank_holds_nothing_back(send):
    send("withdraw", account="bank", amount=50)
    assert send("set_limit", account="bank", limit=10) == ok(before=0)
    assert send("set_limit", account="bank", limit=0) == ok(before=10)
    assert send("withdraw", account="bank", amount=50) == ok(balance=-100, left=None)


def test_set_fee_answers_the_rate_until_then(send):
    assert send("set_fee", kind="withdraw", rate=50) == ok(before=0)
    assert send("set_fee", kind="transfer", rate=7) == ok(before=0)
    assert send("set_fee", kind="withdraw", rate=0) == ok(before=50)
    assert send("set_fee", kind="transfer", rate=10**30) == ok(before=7)
    assert send("audit") == ok(commands=["set_fee"] * 4)


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, False, "5", None, [], {}])
def test_bad_rate_changes_nothing(paying, rate):
    assert paying("set_fee", kind="withdraw", rate=rate) == refused("bad_amount")
    assert paying("set_fee", kind="withdraw", rate=0) == ok(before=100)


@pytest.mark.parametrize("amount, fee", [(1, 1), (100, 1), (101, 2), (200, 2)])
def test_fee_is_rounded_up(paying, amount, fee):
    left = 1000 - amount - fee
    assert paying("withdraw", account="ann", amount=amount) == ok(balance=left, left=left)
    assert balances(paying) == [left, 0, fee]


def test_fee_is_exact_for_huge_amounts(paying):
    paying("deposit", account="ann", amount=10**40)
    paying("withdraw", account="ann", amount=10**30 + 1)
    assert paying("balance", account="bank") == ok(balance=10**28 + 1)


def test_each_kind_has_its_own_rate(paying):
    paying("set_fee", kind="transfer", rate=0)
    assert paying("transfer", amount=100, **MOVE) == ok(left=900)
    assert paying("withdraw", account="ann", amount=100) == ok(balance=799, left=799)


def test_withdraw_records_fee_after_the_command(paying):
    paying("withdraw", account="ann", amount=100)
    assert paying("history", account="ann")["entries"][1:] == [
        entry(2, "withdraw", -100, 900),
        entry(3, "fee", -1, 899),
    ]
    assert paying("history", account="bank") == ok(entries=[entry(4, "fee", 1, 1)])


def test_transfer_to_bank_records_fee_last(paying):
    assert paying("transfer", **{"from": "ann", "to": "bank", "amount": 100}) == ok(left=899)
    assert paying("history", account="ann")["entries"][1:] == [
        entry(2, "transfer", -100, 900),
        entry(4, "fee", -1, 899),
    ]
    assert paying("history", account="bank") == ok(
        entries=[entry(3, "transfer", 100, 100), entry(5, "fee", 1, 101)]
    )


@pytest.mark.parametrize("do, values", [
    ("withdraw", {"account": "ann"}),
    ("transfer", MOVE),
])
def test_needs_money_for_amount_and_fee(paying, do, values):
    assert paying(do, amount=991, **values) == refused("insufficient")
    assert balances(paying) == [1000, 0, 0]
    assert paying(do, amount=990, **values)["left"] == 0


def test_limit_covers_the_fee(paying):
    paying("set_limit", account="ann", limit=10)
    assert paying("withdraw", account="ann", amount=1000) == ok(balance=-10, left=0)


@pytest.mark.parametrize("do, values", [
    ("withdraw", {"account": "ann"}),
    ("transfer", MOVE),
])
@pytest.mark.parametrize("amount", [100, 5000])
def test_frozen_bank_receives_a_fee(paying, do, values, amount):
    paying("set_limit", account="ann", limit=5000)
    paying("freeze", account="bank")
    assert paying(do, amount=amount, **values)["ok"]
    assert balances(paying)[2] == amount // 100


@pytest.mark.parametrize("do, values", [
    ("withdraw", {"account": "bank"}),
    ("transfer", {"from": "bank", "to": "ann"}),
])
def test_nothing_is_taken_from_a_frozen_bank(paying, do, values):
    paying("freeze", account="bank")
    assert paying(do, amount=1, **values) == refused("frozen")
    assert balances(paying) == [1000, 0, 0]


def test_frozen_bank_does_not_matter_without_a_fee(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=10)
    send("freeze", account="bank")
    assert send("withdraw", account="ann", amount=10) == ok(balance=0, left=0)


def test_audit_lists_a_command_with_a_fee_once(paying):
    paying("withdraw", account="ann", amount=100)
    paying("transfer", amount=100, **MOVE)
    assert paying("audit")["commands"][-2:] == ["withdraw", "transfer"]
