import pytest
from helpers import OK, balance, entries, refused, transfer

from splitting import divide


def split(run, amount=100, source="ann", to=(("bob", 2), ("cid", 1)), **fields):
    parts = [{"account": name, "weight": weight} for name, weight in to]
    return run("split", **{"from": source}, to=parts, amount=amount, **fields)


@pytest.fixture
def trio(ann):
    """ann holds 500; bob and cid are empty."""
    ann("open", account="cid")
    return ann


def balances(run):
    return [balance(run, name) for name in ("ann", "bob", "cid")]


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, [2, 1], [67, 33]),
        (100, [1, 2], [33, 67]),
        (100, [1, 1, 1], [34, 33, 33]),
        (2, [1, 1, 1], [1, 1, 0]),
        (10, [1, 4, 2], [1, 6, 3]),
        (7, [5], [7]),
        (10**20 + 1, [1, 1], [5 * 10**19 + 1, 5 * 10**19]),
    ],
)
def test_divide(amount, weights, shares):
    assert divide(amount, weights) == shares


def test_answers_with_shares_and_what_is_left(trio):
    assert split(trio) == {"ok": True, "shares": [67, 33], "left": 400}
    assert balances(trio) == [400, 67, 33]


def test_entries_follow_the_order_of_to_and_the_fee_comes_last(trio):
    trio("set_fee", kind="transfer", rate=100)
    split(trio, to=(("cid", 1), ("bob", 1)))
    assert entries(trio, "ann")[1:] == [
        (2, "split", -100, 400),
        (5, "fee", -1, 399),
    ]
    assert entries(trio, "cid") == [(3, "split", 50, 50)]
    assert entries(trio, "bob") == [(4, "split", 50, 50)]
    assert entries(trio, "bank") == [(6, "fee", 1, 1)]


def test_one_fee_on_the_whole_amount(trio):
    trio("set_fee", kind="transfer", rate=1)
    split(trio, amount=3, to=(("bob", 1), ("cid", 1)))
    assert balance(trio, "bank") == 1


def test_no_fee_from_bank(trio):
    trio("set_fee", kind="transfer", rate=100)
    assert split(trio, source="bank")["left"] is None
    assert balance(trio, "bank") == -100


def test_share_of_zero_is_not_recorded(trio):
    assert split(trio, amount=1)["shares"] == [1, 0]
    assert entries(trio, "cid") == []


@pytest.mark.parametrize("weight", [0, -1, 1.0, True, "1", None])
def test_bad_weight(trio, weight):
    assert split(trio, to=(("bob", weight),)) == refused("bad_amount")


def test_no_receiver(trio):
    assert split(trio, to=()) == refused("bad_amount")


@pytest.mark.parametrize(
    "to",
    [
        (("bob", 1), (" bob ", 1)),
        (("bob", 1), ("ann", 1)),
    ],
)
def test_same_account(trio, to):
    assert split(trio, to=to) == refused("same_account")


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"to": (("eve", 0), (" ", 1))}, "bad_name"),
        ({"to": (("eve", 0),), "by": " "}, "bad_name"),
        ({"to": (("eve", 0),)}, "bad_amount"),
        ({"to": (("bob", 1), ("bob", 1), ("eve", 1))}, "unknown_account"),
    ],
)
def test_order_of_errors(trio, fields, code):
    assert split(trio, **fields) == refused(code)


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("close", {"account": "cid"}, "closed"),
        ("set_owner", {"account": "ann", "owner": "Ann"}, "not_allowed"),
        ("freeze", {"account": "ann"}, "frozen"),
        ("set_daily_limit", {"account": "ann", "amount": 99}, "over_daily_limit"),
        ("hold", {"account": "ann", "amount": 401}, "insufficient"),
        ("set_minimum", {"account": "ann", "amount": 401}, "insufficient"),
        ("set_fee", {"kind": "transfer", "rate": 50000}, "insufficient"),
    ],
)
def test_refusals_change_nothing(trio, do, fields, code):
    assert trio(do, **fields)["ok"]
    assert split(trio) == refused(code)
    assert balances(trio) == [500, 0, 0]


def test_owner_may_split_and_receivers_need_no_permission(trio):
    trio("set_owner", account="ann", owner="Ann")
    trio("set_owner", account="bob", owner="Bob")
    trio("freeze", account="cid")
    assert split(trio, by="Ann")["ok"]


def test_counts_towards_the_daily_limit(trio):
    trio("set_daily_limit", account="ann", amount=100)
    assert split(trio)["ok"]
    assert transfer(trio, "ann", "bob", 1) == refused("over_daily_limit")


def test_batch_audit_and_undo(trio):
    part = {"account": "bob", "weight": 1}
    command = {"do": "split", "from": "ann", "to": [part], "amount": 5}
    assert trio("batch", commands=[command])["ok"]
    split(trio)
    assert trio("audit")["commands"][-2:] == ["batch", "split"]
    assert trio("undo") == OK
    assert balances(trio) == [495, 5, 0]
