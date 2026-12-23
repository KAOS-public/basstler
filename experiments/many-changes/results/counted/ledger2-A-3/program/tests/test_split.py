import pytest

from shares import divide
from test_undo import new_run, ok, refused


@pytest.fixture
def run():
    run = new_run()
    for name in ("ann", "bob", "cid", "dee"):
        run("open", account=name)
    run("deposit", account="ann", amount=1000)
    return run


def split(run, amount=100, source="ann", by=None, **weights):
    weights = weights or {"bob": 2, "cid": 1}
    to = [{"account": name, "weight": weight} for name, weight in weights.items()]
    return run("split", amount=amount, to=to, by=by, **{"from": source})


def balances(run, *names):
    return [run("balance", account=name)["balance"] for name in names]


def entries(run, name):
    found = run("history", account=name)["entries"]
    return [(e["number"], e["kind"], e["amount"]) for e in found]


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, [2, 1], [67, 33]),
        (100, [1, 2], [33, 67]),
        (100, [1, 1, 1], [34, 33, 33]),
        (2, [1, 1, 1], [1, 1, 0]),
        (10, [1, 3, 3], [2, 4, 4]),
        (11, [3, 5, 5], [3, 4, 4]),
        (7, [4], [7]),
        (90, [2, 1], [60, 30]),
        (10**20 + 1, [1, 1], [5 * 10**19 + 1, 5 * 10**19]),
    ],
)
def test_divide(amount, weights, shares):
    assert divide(amount, weights) == shares


def test_split_moves_the_shares(run):
    assert split(run) == ok(shares=[67, 33], left=900)
    assert balances(run, "ann", "bob", "cid") == [900, 67, 33]
    assert run("audit")["commands"][-1] == "split"


def test_entries_come_in_the_order_of_to_and_the_fee_last(run):
    run("set_fee", kind="transfer", rate=1000)
    split(run, cid=1, bob=2)
    assert entries(run, "ann")[1:] == [(2, "split", -100), (5, "fee", -10)]
    assert entries(run, "cid") == [(3, "split", 33)]
    assert entries(run, "bob") == [(4, "split", 67)]
    assert entries(run, "bank") == [(6, "fee", 10)]


def test_one_fee_on_the_whole_amount(run):
    run("set_fee", kind="transfer", rate=1)
    assert split(run, bob=1, cid=1, dee=1) == ok(shares=[34, 33, 33], left=899)


def test_a_share_of_nothing_makes_no_entry(run):
    assert split(run, amount=1) == ok(shares=[1, 0], left=999)
    assert entries(run, "cid") == []


def test_the_bank_pays_no_fee(run):
    run("set_fee", kind="transfer", rate=1000)
    assert split(run, source="bank") == ok(shares=[67, 33], left=None)
    assert balances(run, "bank") == [-100]


@pytest.mark.parametrize("weight", [0, -1, 1.5, 1.0, True, "1", None])
def test_bad_weight(run, weight):
    assert split(run, bob=1, zed=weight) == refused("bad_amount")


def test_bad_amount(run):
    assert split(run, amount=0) == refused("bad_amount")


def test_nobody_to_split_over(run):
    reply = run("split", amount=1, to=[], **{"from": "ann"})
    assert reply == refused("bad_command")


def test_unknown_accounts(run):
    assert split(run, source="zed") == refused("unknown_account")
    assert split(run, ann=1, zed=1) == refused("unknown_account")


def test_same_account(run):
    assert split(run, bob=1, ann=1) == refused("same_account")
    twice = [{"account": "bob", "weight": 1}] * 2
    reply = run("split", amount=10, to=twice, **{"from": "ann"})
    assert reply == refused("same_account")


def test_closed_receiver_refuses_everything(run):
    run("close", account="cid")
    assert split(run) == refused("closed")
    assert balances(run, "ann", "bob") == [1000, 0]


def test_only_the_owner_of_the_payer_may_split(run):
    run("set_owner", account="ann", owner="Ann")
    run("set_owner", account="bob", owner="Bob")
    assert split(run) == refused("not_allowed")
    assert split(run, by="Ann")["ok"]


def test_frozen_accounts_may_receive_but_not_pay(run):
    run("freeze", account="bob")
    assert split(run)["ok"]
    run("freeze", account="ann")
    assert split(run) == refused("frozen")


def test_daily_limit_counts_the_whole_amount_once(run):
    run("set_daily_limit", account="ann", amount=150)
    assert split(run)["ok"]
    assert split(run, amount=51) == refused("over_daily_limit")
    assert split(run, amount=50)["ok"]


def test_amount_and_fee_must_be_covered(run):
    run("set_fee", kind="transfer", rate=1000)
    assert split(run, amount=910) == refused("insufficient")
    assert balances(run, "ann", "bob", "cid", "bank") == [1000, 0, 0, 0]
    assert split(run, amount=909) == ok(shares=[606, 303], left=0)
