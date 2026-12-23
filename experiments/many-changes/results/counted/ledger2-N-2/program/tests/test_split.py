import pytest

from helpers import ask, ok, refused


@pytest.fixture
def bank(bank):
    """ann has 500; bob and cid are empty."""
    ok(bank, "open", account="cid")
    return bank


def to(**weights):
    return [{"account": name, "weight": weight} for name, weight in weights.items()]


def split(bank, amount=100, source="ann", targets=None, **more):
    targets = to(bob=2, cid=1) if targets is None else targets
    fields = {"from": source, "to": targets, "amount": amount, **more}
    return ask(bank, "split", **fields)


def balances(bank):
    return {e["account"]: e["balance"] for e in ok(bank, "accounts")["accounts"]}


def test_divides_by_weight(bank):
    assert split(bank) == {"ok": True, "shares": [67, 33], "left": 400}
    assert balances(bank) == {"bank": 0, "ann": 400, "bob": 67, "cid": 33}


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, (1, 1, 1), [34, 33, 33]),
        (2, (1, 1, 1), [1, 1, 0]),
        (100, (1, 2), [33, 67]),
        (10, (1, 4, 2), [1, 6, 3]),
        (7, (5,), [7]),
    ],
)
def test_left_over_cents(bank, amount, weights, shares):
    ok(bank, "open", account="dan")
    targets = to(**dict(zip(("bob", "cid", "dan"), weights)))
    assert split(bank, amount=amount, targets=targets)["shares"] == shares


@pytest.mark.parametrize("weight", [0, -1, 1.0, True, "1", None])
def test_bad_weight(bank, weight):
    assert split(bank, targets=to(bob=1, eve=weight)) == refused("bad_amount")


def test_empty_list(bank):
    assert split(bank, amount=0, targets=[]) == refused("bad_command")


def test_order_of_errors_of_the_values_and_accounts(bank):
    assert split(bank, amount=0, source="eve") == refused("bad_amount")
    assert split(bank, targets=to(ann=1, eve=1)) == refused("unknown_account")
    assert split(bank, targets=to(ann=1)) == refused("same_account")
    assert split(bank, targets=to(bob=1) * 2) == refused("same_account")
    ok(bank, "close", account="cid")
    assert split(bank) == refused("closed")


def test_order_of_errors_of_the_paying_account(bank):
    ok(bank, "set_owner", account="ann", owner="Ann")
    ok(bank, "freeze", account="ann", by="Ann")
    ok(bank, "set_daily_limit", account="ann", amount=10, by="Ann")
    assert split(bank, amount=900) == refused("not_allowed")
    assert split(bank, amount=900, by="Ann") == refused("frozen")
    ok(bank, "unfreeze", account="ann", by="Ann")
    assert split(bank, amount=900, by="Ann") == refused("over_daily_limit")
    ok(bank, "set_daily_limit", account="ann", amount=None, by="Ann")
    assert split(bank, amount=900, by="Ann") == refused("insufficient")
    assert balances(bank) == {"bank": 0, "ann": 500, "bob": 0, "cid": 0}


def test_one_transfer_fee_on_the_whole_and_entries_in_order(bank):
    ok(bank, "set_fee", kind="transfer", rate=1)
    targets = to(cid=1, bob=1)
    assert split(bank, targets=targets)["left"] == 399
    entries = [
        (entry["number"], name, entry["kind"], entry["amount"])
        for name in ("ann", "cid", "bob", "bank")
        for entry in ok(bank, "history", account=name)["entries"]
        if entry["kind"] != "deposit"
    ]
    assert sorted(entries) == [
        (2, "ann", "split", -100),
        (3, "cid", "split", 50),
        (4, "bob", "split", 50),
        (5, "ann", "fee", -1),
        (6, "bank", "fee", 1),
    ]


def test_fee_must_be_covered(bank):
    ok(bank, "set_fee", kind="transfer", rate=1)
    assert split(bank, amount=500) == refused("insufficient")
    assert balances(bank)["ann"] == 500


def test_from_bank_costs_nothing_and_has_no_bound(bank):
    ok(bank, "set_fee", kind="transfer", rate=100)
    reply = split(bank, source="bank")
    assert reply == {"ok": True, "shares": [67, 33], "left": None}
    assert balances(bank)["bank"] == -100


def test_batch_and_undo(bank):
    command = {"do": "split", "from": "ann", "to": to(bob=1), "amount": 100}
    ok(bank, "batch", commands=[command, command])
    assert balances(bank)["bob"] == 200
    ok(bank, "undo")
    assert balances(bank)["bob"] == 0
    split(bank)
    ok(bank, "undo")
    assert balances(bank) == {"bank": 0, "ann": 500, "bob": 0, "cid": 0}
