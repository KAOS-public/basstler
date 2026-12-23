import pytest

from test_accounts import ask, balance_of, refused
from test_history import entry, history, listed
from test_undo import OK, bank_after, probe, undo

from shares import shares_by_weight

SETUP = [
    {"do": "open", "account": "ann"},
    {"do": "open", "account": "bob"},
    {"do": "open", "account": "cid"},
    {"do": "deposit", "account": "ann", "amount": 1000},
]


def split_command(amount=100, to=(("bob", 2), ("cid", 1)), source="ann", **more):
    parts = [{"account": name, "weight": weight} for name, weight in to]
    return {"do": "split", "from": source, "to": parts, "amount": amount, **more}


def split(bank, *args, **more):
    return bank.answer(split_command(*args, **more))


def done(shares, left):
    return {"ok": True, "shares": shares, "left": left}


@pytest.fixture
def bank():
    return bank_after(SETUP)


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, [2, 1], [67, 33]),
        (100, [1, 2], [33, 67]),
        (100, [1, 1, 1], [34, 33, 33]),
        (101, [1, 1, 1], [34, 34, 33]),
        # The later share lost more than the earlier ones.
        (10, [1, 1, 5], [2, 1, 7]),
        (1, [1, 1], [1, 0]),
        (7, [3], [7]),
        (10**20 + 1, [1, 1], [5 * 10**19 + 1, 5 * 10**19]),
    ],
)
def test_shares_by_weight(amount, weights, shares):
    assert shares_by_weight(amount, weights) == shares


def test_split_moves_the_shares(bank):
    assert split(bank) == done([67, 33], 900)
    assert ask(bank, "balance", "bob") == balance_of(67)
    assert ask(bank, "balance", "cid") == balance_of(33)


def test_entries_come_in_the_order_of_to_and_the_fee_is_taken_once(bank):
    bank.answer({"do": "set_fee", "kind": "transfer", "rate": 50})
    assert split(bank, to=(("cid", 1), ("bob", 1))) == done([50, 50], 899)
    assert history(bank)["entries"][1:] == [
        entry(2, "split", -100, 900),
        entry(5, "fee", -1, 899),
    ]
    assert history(bank, "cid") == listed(entry(3, "split", 50, 50))
    assert history(bank, "bob") == listed(entry(4, "split", 50, 50))
    assert history(bank, "bank") == listed(entry(6, "fee", 1, 1))


def test_share_of_nothing_has_no_entry(bank):
    assert split(bank, 1) == done([1, 0], 999)
    assert history(bank, "cid") == listed()


def test_bank_splits_without_fee_or_end(bank):
    bank.answer({"do": "set_fee", "kind": "transfer", "rate": 1000})
    assert split(bank, source="bank") == done([67, 33], None)
    assert ask(bank, "balance", "bank") == balance_of(-100)


@pytest.mark.parametrize("weight", [0, -1, 1.5, True, "1", None])
def test_bad_weight_comes_before_unknown_account(bank, weight):
    to = (("eve", 1), ("bob", weight))
    assert split(bank, to=to, source="eve") == refused("bad_amount")


@pytest.mark.parametrize("amount, to", [(0, (("bob", 1),)), (5, ())])
def test_bad_amount_or_nobody_to_receive(bank, amount, to):
    assert split(bank, amount, to) == refused("bad_amount")


@pytest.mark.parametrize(
    "to, error",
    [
        ((("bob", 1), ("eve", 1)), "unknown_account"),
        ((("bob", 1), ("bob", 1), ("eve", 1)), "unknown_account"),
        ((("bob", 1), ("bob", 2)), "same_account"),
        ((("bob", 1), ("ann", 1)), "same_account"),
    ],
)
def test_wrong_accounts(bank, to, error):
    assert split(bank, to=to) == refused(error)


def test_closed_and_owner(bank):
    ask(bank, "set_owner", owner="Ann")
    assert split(bank) == refused("not_allowed")
    assert split(bank, by="Ann")["ok"]
    ask(bank, "open", "dee")
    ask(bank, "close", "dee")
    assert split(bank, to=(("dee", 1),)) == refused("closed")


@pytest.mark.parametrize(
    "do, fields, error",
    [
        ("freeze", {}, "frozen"),
        ("set_daily_limit", {"amount": 99}, "over_daily_limit"),
        ("hold", {"amount": 901}, "insufficient"),
    ],
)
def test_refused_split_changes_nothing(bank, do, fields, error):
    ask(bank, do, **fields)
    assert split(bank) == refused(error)
    # probe changes the bank it looks at, so compare with a second one.
    expected = bank_after([*SETUP, {"do": do, "account": "ann", **fields}])
    assert probe(bank) == probe(expected)


def test_split_counts_towards_the_daily_limit(bank):
    ask(bank, "set_daily_limit", amount=150)
    split(bank)
    assert split(bank, 51) == refused("over_daily_limit")


def test_split_is_audited_undone_and_batched(bank):
    assert bank.answer({"do": "batch", "commands": [split_command()]}) == {
        "ok": True,
        "results": [done([67, 33], 900)],
    }
    split(bank)
    assert bank.answer({"do": "audit"})["commands"][-2:] == ["batch", "split"]
    assert undo(bank) == OK
    assert undo(bank) == OK
    assert probe(bank) == probe(bank_after(SETUP))
