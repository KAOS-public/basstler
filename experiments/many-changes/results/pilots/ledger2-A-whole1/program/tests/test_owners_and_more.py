"""Renaming, owners, minimum balance, splitting."""
import pytest


def split_to(*weights):
    return [{"account": name, "weight": weight}
            for name, weight in zip(("bob", "cid", "dee"), weights)]


def test_rename(two):
    two("schedule", **{"from": "ann", "to": "bob"}, amount=1, day=2)
    two("hold", account="ann", amount=1)
    assert two("rename", account="ann", name="anna") == {"ok": True}
    assert two("payments")["payments"][0]["from"] == "anna"
    assert two("holds", account="anna")["holds"]
    assert two("open", account="ann") == {"ok": True}
    assert two.refused("rename", account="bob", name="bob") == "exists"
    assert two.refused("rename", account="bank", name="x") == "reserved"


@pytest.mark.parametrize("do, fields", [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("hold", {"account": "ann", "amount": 1}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("cancel_payment", {"payment": 1}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 1, "day": 2}),
    ("freeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 1}),
    ("set_owner", {"account": "ann", "owner": None}),
    ("rename", {"account": "ann", "name": "x"}),
    ("close", {"account": "ann"}),
    ("split", {"from": "ann", "to": [{"account": "bob", "weight": 1}],
               "amount": 1}),
])
def test_only_the_owner(two, do, fields):
    two("hold", account="ann", amount=1)
    two("schedule", **{"from": "ann", "to": "bob"}, amount=1, day=2)
    assert two("set_owner", account="ann", owner=" Ann Lee ")["before"] is None
    assert two.refused(do, **fields, by="Bob") == "not_allowed"
    assert two.refused(do, **fields) == "not_allowed"


def test_owner_acts_and_payments_need_nobody(two):
    two("schedule", **{"from": "ann", "to": "bob"}, amount=1, day=2)
    two("set_owner", account="ann", owner="Ann Lee")
    assert two("withdraw", account="ann", amount=1, by="Ann Lee ")["ok"]
    assert two("deposit", account="ann", amount=1)["ok"]
    assert two("next_day")["failed"] == []


def test_minimum(two):
    two("set_limit", account="ann", limit=500)
    assert two("set_minimum", account="ann", amount=200)["before"] == 0
    assert two("available", account="ann")["available"] == 800
    assert two.refused("withdraw", account="ann", amount=801) == (
        "insufficient")
    assert two.refused("set_minimum", account="ann", amount=1001) == (
        "insufficient")
    assert two.refused("set_minimum", account="bank", amount=1) == "reserved"


def test_minimum_can_be_removed_while_in_credit(two):
    two("set_limit", account="bob", limit=500)
    two("withdraw", account="bob", amount=100)
    assert two("set_minimum", account="bob", amount=0)["ok"]


def test_split(two):
    two.funded("cid", 0)
    two.funded("dee", 0)
    two("set_fee", kind="transfer", rate=100)
    answer = two("split", **{"from": "ann"}, to=split_to(1, 1, 1), amount=101)
    assert answer == {"ok": True, "shares": [34, 34, 33], "left": 897}
    numbers = [two("history", account=name)["entries"][0]["number"]
               for name in ("bob", "cid", "dee")]
    assert numbers == sorted(numbers)


def test_split_gives_cents_to_the_biggest_loss(two):
    two.funded("cid", 0)
    answer = two("split", **{"from": "ann"}, to=split_to(1, 2), amount=100)
    assert answer["shares"] == [33, 67]


@pytest.mark.parametrize("to, error", [
    (split_to(0), "bad_amount"),
    ([], "bad_amount"),
    (split_to(1) * 2, "same_account"),
    ([{"account": "ann", "weight": 1}], "same_account"),
])
def test_split_refused(two, to, error):
    assert two.refused("split", **{"from": "ann"}, to=to, amount=1) == error
