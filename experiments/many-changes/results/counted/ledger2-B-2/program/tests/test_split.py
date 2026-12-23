import pytest

from tests.answers import command, ok, refused


def to(*pairs):
    return [{"account": account, "weight": weight} for account, weight in pairs]


def split(amount=100, source="ann", targets=(("bob", 2), ("cid", 1)), **values):
    return command("split", **{"from": source, "to": to(*targets), "amount": amount}, **values)


@pytest.fixture
def funded(send):
    """ann has 1000; bob, cid and dee have nothing."""
    for name in ("ann", "bob", "cid", "dee"):
        send("open", account=name)
    send("deposit", account="ann", amount=1000)
    return send


def balances(send, *names):
    return [send("balance", account=name)["balance"] for name in names]


def entries(send, account):
    return [
        (entry["number"], entry["kind"], entry["amount"])
        for entry in send("history", account=account)["entries"]
    ]


def test_divides_by_weight(funded):
    assert funded(**split()) == ok(shares=[67, 33], left=900)
    assert balances(funded, "ann", "bob", "cid") == [900, 67, 33]


@pytest.mark.parametrize("amount, weights, shares", [
    (100, [5], [100]),
    (100, [1, 2], [33, 67]),
    (100, [1, 1, 1], [34, 33, 33]),
    (101, [1, 1, 1], [34, 34, 33]),
    (10, [1, 4, 2], [1, 6, 3]),
    (1, [1, 1], [1, 0]),
    (2, [1, 1, 5], [0, 0, 2]),
    (10**30 + 1, [1, 1], [5 * 10**29 + 1, 5 * 10**29]),
    (3, [10**30, 10**30 + 1], [1, 2]),
])
def test_left_over_cents_go_to_the_greatest_losses(funded, amount, weights, shares):
    funded("deposit", account="bank", amount=1)
    targets = list(zip(("bob", "cid", "dee"), weights))
    assert funded(**split(amount, "bank", targets)) == ok(shares=shares, left=None)
    assert balances(funded, *[name for name, _ in targets]) == shares


def test_entries_follow_the_order_of_to_and_the_fee_comes_last(funded):
    funded("set_fee", kind="transfer", rate=100)
    funded("set_fee", kind="withdraw", rate=5000)
    assert funded(**split(101, targets=(("cid", 1), ("bank", 1)))) == ok(shares=[51, 50], left=897)
    assert entries(funded, "ann")[1:] == [(2, "split", -101), (5, "fee", -2)]
    assert entries(funded, "cid") == [(3, "split", 51)]
    assert entries(funded, "bank") == [(4, "split", 50), (6, "fee", 2)]


def test_one_fee_on_the_whole_amount(funded):
    funded("set_fee", kind="transfer", rate=1)
    assert funded(**split(3, targets=(("bob", 1), ("cid", 1), ("dee", 1))))["left"] == 996
    assert balances(funded, "bank") == [1]


def test_share_of_zero_writes_no_entry(funded):
    assert funded(**split(1, targets=(("bob", 1), ("cid", 1))))["shares"] == [1, 0]
    assert entries(funded, "cid") == []


@pytest.mark.parametrize("weight", [0, -1, 1.0, 1.5, True, "1", None, [], {}])
def test_bad_weight(funded, weight):
    assert funded(**split(targets=(("eve", 1), ("ann", weight)))) == refused("bad_amount")


@pytest.mark.parametrize("values", [split(0), split(targets=())])
def test_bad_amount_or_nobody_to_get_it(funded, values):
    assert funded(**values) == refused("bad_amount")


@pytest.mark.parametrize("targets", [
    (("bob", 1), ("bob", 1)),
    (("bob", 1), ("ann", 1)),
])
def test_same_account(funded, targets):
    funded("close", account="bob")
    assert funded(**split(5000, targets=targets)) == refused("same_account")


@pytest.mark.parametrize("source, targets", [
    ("eve", (("bob", 1),)),
    ("ann", (("bob", 1), ("bob", 1), ("eve", 1))),
    ("ann", ((" bob ", 1),)),
])
def test_unknown_account(funded, source, targets):
    assert funded(**split(source=source, targets=targets)) == refused("unknown_account")


@pytest.mark.parametrize("setup, code", [
    (command("close", account="cid"), "closed"),
    (command("set_owner", account="ann", owner="Ann"), "not_allowed"),
    (command("freeze", account="ann"), "frozen"),
    (command("set_daily_limit", account="ann", amount=99), "over_daily_limit"),
    (command("hold", account="ann", amount=901), "insufficient"),
    (command("set_minimum", account="ann", amount=901), "insufficient"),
])
def test_refusal_changes_nothing(funded, setup, code):
    funded(**setup)
    assert funded(**split()) == refused(code)
    assert balances(funded, "ann", "bob") == [1000, 0]
    assert funded("audit")["commands"][-1] == setup["do"]


def test_amount_and_fee_must_both_fit(funded):
    funded("set_fee", kind="transfer", rate=100)
    assert funded(**split(991)) == refused("insufficient")
    assert funded(**split(990))["left"] == 0


def test_daily_limit_counts_the_amount_but_not_the_fee(funded):
    funded("set_fee", kind="transfer", rate=100)
    funded("set_daily_limit", account="ann", amount=100)
    assert funded(**split())["ok"] is True
    assert funded("withdraw", account="ann", amount=1) == refused("over_daily_limit")


def test_frozen_receivers_get_their_share(funded):
    funded("freeze", account="bob")
    assert funded(**split())["shares"] == [67, 33]


def test_in_a_batch_and_taken_back(funded):
    assert funded("batch", commands=[split()]) == ok(results=[ok(shares=[67, 33], left=900)])
    assert funded("undo") == ok()
    assert balances(funded, "ann", "bob", "cid") == [1000, 0, 0]
    refusing = [split(), split(5000)]
    assert funded("batch", commands=refusing) == {**refused("insufficient"), "at": 1}
    assert balances(funded, "ann", "bob", "cid") == [1000, 0, 0]
