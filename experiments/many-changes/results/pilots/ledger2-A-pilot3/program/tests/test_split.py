import pytest

from helpers import refused

UNDONE = {"ok": True}



def to(**weights):
    """The receivers, in the order given."""
    return [{"account": name, "weight": weight} for name, weight in weights.items()]


def split(ask, amount=100, source="ann", receivers=None, **more):
    receivers = to(bob=2, cid=1) if receivers is None else receivers
    return ask("split", **{"from": source, "to": receivers, "amount": amount}, **more)


@pytest.fixture
def send(ask):
    """Ann holds 1000; Bob, Cid and Dee nothing."""
    for account in ("ann", "bob", "cid", "dee"):
        ask("open", account=account)
    ask("deposit", account="ann", amount=1000)
    return ask


def balances(send, *accounts):
    return [send("balance", account=account)["balance"] for account in accounts]


def entries(send, account):
    return send("history", account=account)["entries"]


def test_divides_by_weight(send):
    assert split(send) == {"ok": True, "shares": [67, 33], "left": 900}
    assert balances(send, "ann", "bob", "cid") == [900, 67, 33]


@pytest.mark.parametrize(
    "amount, receivers, shares",
    [
        (100, to(bob=1), [100]),
        (100, to(bob=1, cid=1, dee=1), [34, 33, 33]),
        (101, to(bob=1, cid=1, dee=1), [34, 34, 33]),
        (100, to(cid=1, bob=2), [33, 67]),
        (10, to(bob=1, cid=2, dee=4), [1, 3, 6]),
        (2, to(bob=1, cid=1, dee=1), [1, 1, 0]),
        (1, to(bob=1, cid=3), [0, 1]),
        (10**20 + 1, to(bob=1, cid=1), [5 * 10**19 + 1, 5 * 10**19]),
    ],
)
def test_left_over_cents(send, amount, receivers, shares):
    reply = split(send, amount, source="bank", receivers=receivers)
    assert reply == {"ok": True, "shares": shares, "left": None}


def test_one_fee_of_a_transfer_on_the_whole_amount(send):
    send("set_fee", kind="transfer", rate=100)
    send("set_fee", kind="withdraw", rate=5000)
    assert split(send, 101)["left"] == 1000 - 101 - 2
    assert balances(send, "bank") == [2]
    assert [(e["kind"], e["amount"]) for e in entries(send, "ann")[1:]] == [
        ("split", -101),
        ("fee", -2),
    ]


def test_entries_follow_the_order_of_to(send):
    send("set_fee", kind="transfer", rate=100)
    split(send, receivers=to(dee=1, bob=1, cid=1))
    numbers = [
        entries(send, account)[-1]["number"]
        for account in ("dee", "bob", "cid", "ann", "bank")
    ]
    assert numbers == [3, 4, 5, 6, 7]


def test_share_of_nothing_has_no_entry_and_may_reach_frozen(send):
    send("freeze", account="cid")
    assert split(send, 1)["shares"] == [1, 0]
    assert entries(send, "cid") == []


@pytest.mark.parametrize("weight", [0, -1, 1.0, 1.5, True, "1", None])
def test_bad_weight(send, weight):
    assert split(send, receivers=to(bob=1, cid=weight)) == refused("bad_amount")
    assert balances(send, "ann", "bob") == [1000, 0]


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, None])
def test_bad_amount(send, amount):
    assert split(send, amount) == refused("bad_amount")


def test_needs_a_receiver(send):
    assert split(send, receivers=[]) == refused("bad_amount")


@pytest.mark.parametrize(
    "receivers",
    [
        to(bob=1) + to(bob=1),
        to(bob=1) + to(**{" bob ": 2}),
        to(bob=1, ann=1),
        to(eve=1) + to(eve=1),
    ],
)
def test_same_account(send, receivers):
    assert split(send, receivers=receivers) == refused("same_account")
    assert balances(send, "ann", "bob") == [1000, 0]


@pytest.mark.parametrize(
    "changed, code",
    [
        ({"source": "", "amount": 0}, "bad_name"),
        ({"receivers": to(bob=0) + to(**{"": 1})}, "bad_name"),
        ({"receivers": to(bob=0, ann=1)}, "bad_amount"),
        ({"receivers": to(eve=1), "amount": 0}, "bad_amount"),
        ({"receivers": to(bob=1, eve=1)}, "unknown_account"),
        ({"source": "eve"}, "unknown_account"),
    ],
)
def test_order_of_errors(send, changed, code):
    assert split(send, **changed) == refused(code)


def test_unknown_comes_before_closed(send):
    send("close", account="bob")
    assert split(send) == refused("closed")
    assert split(send, receivers=to(bob=1, eve=1)) == refused("unknown_account")


def test_only_the_owner_may_split(send):
    send("set_owner", account="ann", owner="Ann Lee")
    assert split(send) == refused("not_allowed")
    assert split(send, by="Ann Lee")["ok"]


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("freeze", {}, "frozen"),
        ("set_daily_limit", {"amount": 99}, "over_daily_limit"),
        ("hold", {"amount": 901}, "insufficient"),
    ],
)
def test_refused_like_a_transfer(send, do, fields, code):
    send(do, account="ann", **fields)
    assert split(send) == refused(code)
    assert balances(send, "ann", "bob", "cid") == [1000, 0, 0]


def test_money_must_cover_the_fee(send):
    send("set_fee", kind="transfer", rate=100)
    assert split(send, 991) == refused("insufficient")
    assert split(send, 990)["left"] == 0


def test_counts_towards_the_daily_limit(send):
    send("set_daily_limit", account="ann", amount=100)
    assert split(send)["ok"]
    assert split(send, 1) == refused("over_daily_limit")


@pytest.mark.parametrize("in_batch", [False, True])
def test_undo_runs_it_as_it_was_given(send, in_batch):
    receivers = to(bob=2, cid=1)
    if in_batch:
        step = {"do": "split", "from": "ann", "to": receivers, "amount": 100}
        send("batch", commands=[step])
    else:
        split(send, receivers=receivers)
    receivers[0]["weight"] = 50
    send("open", account="eve")
    assert send("undo") == UNDONE
    assert balances(send, "bob", "cid") == [67, 33]
