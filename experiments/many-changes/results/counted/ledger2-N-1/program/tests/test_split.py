import pytest

# ann and bob, with the helpers of the basic tests.
from test_bank import accepted, refused, run


@pytest.fixture
def three(two_accounts):
    """ann has 100 cents, bob and cid have none."""
    run(two_accounts, "open", "cid")
    return two_accounts


def split(bank, amount=100, source="ann", to=(("bob", 2), ("cid", 1)), **fields):
    receivers = [{"account": name, "weight": weight} for name, weight in to]
    command = {"do": "split", "from": source, "to": receivers, "amount": amount}
    return bank.handle({**command, **fields})


def balances(bank, *names):
    return [run(bank, "balance", name)["balance"] for name in names]


def entries(bank, account):
    history = run(bank, "history", account)["entries"]
    return [(e["number"], e["kind"], e["amount"]) for e in history]


def test_divides_by_weight(three):
    assert split(three) == accepted(shares=[67, 33], left=0)
    assert balances(three, "ann", "bob", "cid") == [0, 67, 33]


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, (1, 2), [33, 67]),
        (100, (1, 1, 1), [34, 33, 33]),
        (2, (1, 1, 1), [1, 1, 0]),
        (5, (3, 3, 1), [2, 2, 1]),
        (90, (2, 1), [60, 30]),
        (7, (9,), [7]),
    ],
)
def test_left_over_cents(bank, amount, weights, shares):
    names = ["bob", "cid", "dan"][: len(weights)]
    for name in names:
        run(bank, "open", name)
    assert split(bank, amount, to=zip(names, weights))["shares"] == shares
    assert balances(bank, *names) == shares


def test_large_amounts_lose_no_cent(three):
    amount = 10**20 + 1
    run(three, "deposit", amount=amount)
    half = amount // 2
    answer = split(three, amount, to=(("bob", 1), ("cid", 1)))
    assert answer["shares"] == [half + 1, half]


def test_entries_in_the_order_of_to_and_none_for_zero(three):
    split(three, 1, to=(("cid", 1), ("bob", 1)))
    split(three, 10, to=(("cid", 1), ("bob", 1)))
    assert entries(three, "ann")[1:] == [(2, "split", -1), (4, "split", -10)]
    assert entries(three, "cid") == [(3, "split", 1), (5, "split", 5)]
    assert entries(three, "bob") == [(6, "split", 5)]


def test_costs_one_transfer_fee(three):
    three.handle({"do": "set_fee", "kind": "transfer", "rate": 100})
    assert split(three, 50) == accepted(shares=[33, 17], left=49)
    assert balances(three, "bank") == [1]
    assert [e[1:] for e in entries(three, "ann")[1:]] == [
        ("split", -50),
        ("fee", -1),
    ]
    assert split(three, 49) == refused("insufficient")


def test_no_fee_from_bank(three):
    three.handle({"do": "set_fee", "kind": "transfer", "rate": 100})
    assert split(three, source="bank") == accepted(shares=[67, 33], left=None)
    assert balances(three, "bank") == [-100]


@pytest.mark.parametrize("weight", [0, -1, 1.0, True, "1", None])
def test_bad_weight(three, weight):
    assert split(three, to=(("bob", 1), ("cat", weight))) == refused("bad_amount")


def test_bad_amount_and_empty_to(three):
    assert split(three, 0) == refused("bad_amount")
    assert split(three, to=()) == refused("bad_amount")


@pytest.mark.parametrize(
    "source, names",
    [("ann", ("bob", "bob")), ("ann", ("bob", "ann")), ("bob", ("bob",))],
)
def test_same_account(three, source, names):
    to = [(name, 1) for name in names]
    assert split(three, source=source, to=to) == refused("same_account")


def test_error_order_and_nothing_changes(three):
    unknown = (("bob", 1), ("bob", 1), ("cat", 1))
    assert split(three, to=unknown) == refused("unknown_account")
    assert split(three, source="cat") == refused("unknown_account")
    run(three, "close", "cid")
    assert split(three, to=(("cid", 1), ("cid", 1))) == refused("same_account")
    run(three, "set_owner", owner="Ann")
    assert split(three) == refused("closed")
    run(three, "freeze", by="Ann")
    assert split(three, to=(("bob", 1),)) == refused("not_allowed")
    run(three, "set_daily_limit", amount=1, by="Ann")
    assert split(three, 200, to=(("bob", 1),), by="Ann") == refused("frozen")
    run(three, "unfreeze", by="Ann")
    answer = split(three, 200, to=(("bob", 1),), by="Ann")
    assert answer == refused("over_daily_limit")
    assert balances(three, "ann", "bob") == [100, 0]


def test_frozen_accounts_can_receive(three):
    run(three, "freeze", "bob")
    assert split(three)["ok"]


def test_holds_count_as_gone(three):
    run(three, "hold", amount=1)
    assert split(three) == refused("insufficient")


def test_counts_toward_the_daily_limit(three):
    run(three, "set_daily_limit", amount=60)
    assert split(three, 50)["ok"]
    assert split(three, 11) == refused("over_daily_limit")


def test_audit_undo_and_batch(three):
    command = {"do": "split", "from": "ann", "amount": 100}
    command["to"] = [{"account": "bob", "weight": 1}]
    batch = {"do": "batch", "commands": [command, command]}
    assert three.handle(batch) == {**refused("insufficient"), "at": 1}
    assert balances(three, "ann", "bob") == [100, 0]
    split(three)
    assert three.handle({"do": "audit"})["commands"][-1] == "split"
    three.handle({"do": "undo"})
    assert balances(three, "ann", "bob", "cid") == [100, 0, 0]
