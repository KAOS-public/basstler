import pytest

from commands import answer
from journal import Journal
from test_accounts import refused


@pytest.fixture
def run():
    """Send commands one by one to a bank where ann has 1000."""
    journal = Journal()

    def send(do, **fields):
        return answer(journal, {"do": do, **fields})

    for name in ("ann", "bob", "cid", "dee"):
        send("open", account=name)
    send("deposit", account="ann", amount=1000)
    return send


def to(*pairs):
    return [{"account": name, "weight": weight} for name, weight in pairs]


def split(run, amount=100, receivers=None, **fields):
    receivers = to(("bob", 2), ("cid", 1)) if receivers is None else receivers
    return run("split", **{"from": "ann"}, to=receivers, amount=amount, **fields)


def balances(run):
    return {a["account"]: a["balance"] for a in run("accounts")["accounts"]}


def test_answers_shares_and_left(run):
    assert split(run) == {"ok": True, "shares": [67, 33], "left": 900}
    assert balances(run) == {"bank": 0, "ann": 900, "bob": 67, "cid": 33, "dee": 0}


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, (1, 1, 1), [34, 33, 33]),
        (101, (1, 1, 1), [34, 34, 33]),
        (10, (1, 2, 4), [1, 3, 6]),  # lost 3/7, 6/7, 5/7
        (1, (1, 1), [1, 0]),
        (1, (1, 2), [0, 1]),
        (10**30 + 1, (10**20, 10**20), [5 * 10**29 + 1, 5 * 10**29]),
    ],
)
def test_rounding(run, amount, weights, shares):
    run("deposit", account="ann", amount=amount)
    receivers = to(*zip(("bob", "cid", "dee"), weights))
    assert split(run, amount, receivers)["shares"] == shares


@pytest.mark.parametrize("weight", [0, -1, 1.0, "1", True, None])
def test_bad_weight(run, weight):
    assert split(run, receivers=to(("zed", weight))) == refused("bad_amount")


def test_empty_list_and_bad_amount(run):
    assert split(run, receivers=[]) == refused("bad_amount")
    assert split(run, amount=0) == refused("bad_amount")


@pytest.mark.parametrize(
    "receivers, code",
    [
        (to(("bob", 1), ("bob", 1)), "same_account"),
        (to(("bob", 1), ("ann", 1)), "same_account"),
        (to(("bob", 1), ("zed", 1)), "unknown_account"),
        (to(("bob", 1), (" cid", 1)), "unknown_account"),
    ],
)
def test_refused_accounts(run, receivers, code):
    assert split(run, receivers=receivers) == refused(code)
    assert balances(run)["bob"] == 0


def test_closed_receiver(run):
    run("close", account="cid")
    assert split(run) == refused("closed")


def test_fee_of_one_transfer_and_entry_order(run):
    run("set_fee", kind="transfer", rate=150)
    receivers = to(("cid", 1), ("bank", 1), ("bob", 1))
    assert split(run, 100, receivers)["left"] == 898  # fee 1.5, rounded up
    entries = [
        (e["number"], name, e["kind"], e["amount"])
        for name in ("ann", "cid", "bank", "bob")
        for e in run("history", account=name)["entries"]
        if e["kind"] != "deposit"
    ]
    assert sorted(entries) == [
        (2, "ann", "split", -100),
        (3, "cid", "split", 34),
        (4, "bank", "split", 33),
        (5, "bob", "split", 33),
        (6, "ann", "fee", -2),
        (7, "bank", "fee", 2),
    ]


def test_share_of_zero_writes_no_entry(run):
    split(run, 1)
    assert run("history", account="cid")["entries"] == []


@pytest.mark.parametrize(
    "setup, code",
    [
        (("freeze", {}), "frozen"),
        (("set_daily_limit", {"amount": 99}), "over_daily_limit"),
        (("set_minimum", {"amount": 901}), "insufficient"),
        (("hold", {"amount": 901}), "insufficient"),
        (("set_owner", {"owner": "eve"}), "not_allowed"),
    ],
)
def test_refused_by_payer_state(run, setup, code):
    do, fields = setup
    run(do, account="ann", **fields)
    assert split(run) == refused(code)
    assert balances(run)["bob"] == 0


def test_owner_of_payer_only_and_frozen_receiver(run):
    run("set_owner", account="ann", owner="eve")
    run("set_owner", account="bob", owner="bo")
    run("freeze", account="cid")
    assert split(run, by="eve")["ok"]


def test_from_bank_pays_no_fee(run):
    run("set_fee", kind="transfer", rate=100)
    reply = run("split", **{"from": "bank"}, to=to(("bob", 1)), amount=500)
    assert reply == {"ok": True, "shares": [500], "left": None}
    assert balances(run)["bank"] == -500


def test_audit_batch_and_undo(run):
    step = {"do": "split", "from": "ann", "to": to(("bob", 1)), "amount": 5}
    assert run("batch", commands=[step])["results"][0]["shares"] == [5]
    split(run)
    assert run("audit")["commands"][-2:] == ["batch", "split"]
    run("undo")
    assert balances(run)["ann"] == 995
    assert balances(run)["bob"] == 5
