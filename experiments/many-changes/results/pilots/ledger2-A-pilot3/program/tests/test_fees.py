import pytest

from helpers import pay, refused


@pytest.fixture
def send(ask_ann):
    """Ann holds 1000, Bob nothing; both fees are one percent."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=1000)
    for kind in ("withdraw", "transfer"):
        ask_ann("set_fee", kind=kind, rate=100)
    return ask_ann


def balances(send):
    return [send("balance", name)["balance"] for name in ("ann", "bob", "bank")]


def changes(send, account):
    """The history of an account without the numbers of the entries."""
    return [
        (entry["kind"], entry["amount"], entry["balance"])
        for entry in send("history", account)["entries"]
    ]


def numbers(send, account):
    return [entry["number"] for entry in send("history", account)["entries"]]


def test_bank_exists_from_the_start(ask_ann):
    assert ask_ann("balance", "bank") == {"ok": True, "balance": 0}
    assert ask_ann("history", "bank") == {"ok": True, "entries": []}
    assert ask_ann("open", " bank ") == refused("exists")


def test_rates_are_zero_at_the_start(ask_ann):
    for kind in ("withdraw", "transfer"):
        assert ask_ann("set_fee", kind=kind, rate=0) == {"ok": True, "before": 0}


def test_each_kind_has_its_own_rate(ask_ann):
    ask_ann("set_fee", kind="withdraw", rate=50)
    assert ask_ann("set_fee", kind="transfer", rate=7)["before"] == 0
    assert ask_ann("set_fee", kind="withdraw", rate=20000)["before"] == 50
    assert ask_ann("set_fee", kind="transfer", rate=0)["before"] == 7


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, "5", None, [1]])
def test_bad_rate_changes_nothing(send, rate):
    assert send("set_fee", kind="withdraw", rate=rate) == refused("bad_amount")
    assert send("set_fee", kind="withdraw", rate=0)["before"] == 100


@pytest.mark.parametrize("kind", ["deposit", "Withdraw", "", None, 1, ["withdraw"]])
def test_unknown_kind_comes_before_bad_rate(send, kind):
    assert send("set_fee", kind=kind, rate=-1) == refused("unknown_command")


def test_withdraw_takes_the_fee(send):
    answer = send("withdraw", amount=200)
    assert answer == {"ok": True, "balance": 798, "left": 798}
    assert balances(send) == [798, 0, 2]
    assert changes(send, "ann")[1:] == [("withdraw", -200, 800), ("fee", -2, 798)]
    assert changes(send, "bank") == [("fee", 2, 2)]
    assert numbers(send, "ann") + numbers(send, "bank") == [1, 2, 3, 4]


def test_transfer_records_the_fee_after_both_sides(send):
    assert pay(send, 200) == {"ok": True, "left": 798}
    assert balances(send) == [798, 200, 2]
    assert numbers(send, "ann") == [1, 2, 4]
    assert numbers(send, "bob") == [3]
    assert numbers(send, "bank") == [5]


def test_transfer_to_bank_gives_it_amount_and_fee(send):
    assert pay(send, 200, target="bank") == {"ok": True, "left": 798}
    assert changes(send, "bank") == [("transfer", 200, 200), ("fee", 2, 202)]


@pytest.mark.parametrize(
    "rate, amount, fee",
    [(50, 200, 1), (50, 201, 2), (1, 1, 1), (100, 100, 1), (20000, 3, 6)],
)
def test_fee_is_rounded_up(send, rate, amount, fee):
    send("set_fee", kind="withdraw", rate=rate)
    assert send("withdraw", amount=amount)["balance"] == 1000 - amount - fee


def test_no_fee_at_rate_zero(send):
    send("set_fee", kind="withdraw", rate=0)
    send("withdraw", amount=10)
    assert changes(send, "bank") == []


def test_deposit_has_no_fee(send):
    send("deposit", "bob", amount=500)
    assert balances(send) == [1000, 500, 0]


@pytest.mark.parametrize("do", ["withdraw", "transfer"])
def test_money_must_cover_amount_and_fee(send, do):
    request = {"from": "ann", "to": "bob", "amount": 991}
    assert send(do, **request) == refused("insufficient")
    assert balances(send) == [1000, 0, 0]
    assert send(do, **{**request, "amount": 990})["left"] == 0


def test_credit_limit_can_pay_the_fee(send):
    send("set_limit", limit=10)
    assert send("withdraw", amount=1000) == {"ok": True, "balance": -10, "left": 0}


@pytest.mark.parametrize("amount, left", [(5000, -5000), (1, -1)])
def test_bank_pays_without_end_and_without_fee(send, amount, left):
    answer = send("withdraw", "bank", amount=amount)
    assert answer == {"ok": True, "balance": left, "left": None}
    assert changes(send, "bank") == [("withdraw", -amount, left)]


def test_transfer_from_bank(send):
    assert pay(send, 500, source="bank") == {"ok": True, "left": None}
    assert balances(send) == [1000, 500, -500]


def test_limit_of_bank_does_not_bind_it(send):
    send("withdraw", "bank", amount=50)
    assert send("set_limit", "bank", limit=0) == {"ok": True, "before": 0}
    assert send("withdraw", "bank", amount=1)["balance"] == -51


def test_frozen_bank_still_collects_fees(send):
    send("freeze", "bank")
    assert send("withdraw", amount=100)["ok"]
    assert pay(send, 100)["ok"]
    assert balances(send) == [798, 100, 2]


def test_set_fee_is_audited(ask):
    ask("set_fee", kind="transfer", rate=1)
    assert ask("audit") == {"ok": True, "commands": ["set_fee"]}
