import pytest

from bank.commands.money import split_by_weight


@pytest.mark.parametrize("amount, weights, shares", [
    (100, [2, 1], [67, 33]),
    (100, [1, 1, 1], [34, 33, 33]),
    (5, [1, 3, 3], [1, 2, 2]),
    (1, [1, 1], [1, 0]),
])
def test_split_by_weight(amount, weights, shares):
    assert split_by_weight(amount, weights) == shares


def parts(*names):
    return [{"account": name, "weight": 1} for name in names]


def test_split(ann):
    ann.fund("cid")
    ann.ok("set_fee", kind="transfer", amount=7)
    assert ann.ok("split", from_="ann", to=parts("cid", "bob"),
                  amount=101) == {"shares": [51, 50]}
    assert ann.moves("ann")[-2:] == [(2, "split", -101), (5, "fee", -7)]
    assert ann.moves("cid") == [(3, "split", 51)]
    for to in [parts("bob", "bob"), parts("ann")]:
        assert ann.error("split", from_="ann", to=to,
                         amount=1) == "same_account"
    bad = [{"account": "no", "weight": 0}]
    assert ann.error("split", from_="ann", to=bad, amount=1) == "bad_amount"


def test_summary(ann):
    ann.ok("set_fee", kind="transfer", amount=5)
    ann.ok("next_day")
    ann.ok("transfer", from_="ann", to="bob", amount=30)
    items = {item.pop("account"): item
             for item in ann.ok("summary", day=2)["accounts"]}
    assert items == {
        "ann": {"start": 1000, "in": 0, "out": 30, "fees": 5, "end": 965},
        "bank": {"start": 0, "in": 5, "out": 0, "fees": 0, "end": 5},
        "bob": {"start": 0, "in": 30, "out": 0, "fees": 0, "end": 30},
    }
    for day in [0, 3, True]:
        assert ann.error("summary", day=day) == "bad_day"
