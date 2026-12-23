import pytest

from test_holds import bank, hold, refused, run  # noqa: F401


def to(*pairs):
    return [{"account": name, "weight": weight} for name, weight in pairs]


def split(bank, amount=100, targets=None, source="ann", **more):
    targets = to(("bob", 2), ("cid", 1)) if targets is None else targets
    return run(bank, "split", to=targets, amount=amount,
               **{"from": source}, **more)


def history(bank, account):
    return [(e["number"], e["kind"], e["amount"])
            for e in run(bank, "history", account=account)["entries"]]


@pytest.fixture
def three(bank):  # noqa: F811
    for name in ("bob", "cid", "dee"):
        run(bank, "open", account=name)
    return bank


@pytest.mark.parametrize("amount, weights, shares", [
    (100, (2, 1), [67, 33]),
    (100, (1, 2), [33, 67]),
    (100, (1, 1, 1), [34, 33, 33]),
    (2, (1, 1, 1), [1, 1, 0]),
    (5, (1, 4, 2), [1, 3, 1]),
    (7, (9,), [7]),
])
def test_shares(three, amount, weights, shares):
    targets = to(*zip(("bob", "cid", "dee"), weights))
    assert split(three, amount, targets) == {
        "ok": True, "shares": shares, "left": 100 - amount}


def test_huge_amounts_stay_exact(three):
    big = 10 ** 30 + 1
    assert split(three, big, source="bank")["shares"] == [
        666666666666666666666666666667, 333333333333333333333333333334]


def test_entries_in_the_order_of_to_and_fee_of_one_transfer(three):
    run(three, "set_fee", kind="transfer", rate=150)
    answer = split(three, 90, to(("cid", 1), ("bob", 1), ("dee", 1)))
    assert answer == {"ok": True, "shares": [30, 30, 30], "left": 8}
    assert history(three, "ann")[1:] == [(2, "split", -90), (6, "fee", -2)]
    assert history(three, "cid") == [(3, "split", 30)]
    assert history(three, "bob") == [(4, "split", 30)]
    assert history(three, "dee") == [(5, "split", 30)]
    assert history(three, "bank") == [(7, "fee", 2)]


def test_share_of_nothing_writes_no_entry(three):
    split(three, 1)
    assert history(three, "cid") == []


@pytest.mark.parametrize("weight", [0, -1, None, True, "2", 2.0])
def test_bad_weight(three, weight):
    targets = to(("nobody", 1), ("bob", weight))
    assert split(three, targets=targets) == refused("bad_amount")


@pytest.mark.parametrize("targets", [
    [], "bob", 5, {}, [5], [{"account": "bob"}], [{"weight": 1}]])
def test_to_that_is_no_list_of_accounts(three, targets):
    assert split(three, 0, targets) == refused("bad_command")


@pytest.mark.parametrize("targets", [
    to(("bob", 1), ("bob", 1)), to(("bob", 1), ("ann", 1))])
def test_same_account(three, targets):
    assert split(three, 1000, targets) == refused("same_account")


def test_error_order(three):
    run(three, "close", account="cid")
    twice = to(("bob", 1), ("bob", 1), ("nobody", 1))
    assert split(three, targets=twice) == refused("unknown_account")
    assert split(three, targets=to(("cid", 1), ("cid", 1))) == refused(
        "same_account")
    run(three, "set_owner", account="ann", owner="Ann")
    assert split(three) == refused("closed")
    targets = to(("bob", 1))
    assert split(three, 101, targets) == refused("not_allowed")
    run(three, "set_daily_limit", account="ann", amount=50, by="Ann")
    run(three, "freeze", account="ann", by="Ann")
    assert split(three, 101, targets, by="Ann") == refused("frozen")
    run(three, "unfreeze", account="ann", by="Ann")
    assert split(three, 101, targets, by="Ann") == refused("over_daily_limit")
    assert split(three, 50, targets, by="Ann")["ok"]


def test_refusal_changes_nothing(three):
    hold(three, 1)
    assert split(three) == refused("insufficient")
    assert history(three, "bob") == []
    assert split(three, 99)["left"] == 0


def test_batch_undo_and_audit(three):
    batch = [{"do": "split", "from": "ann", "amount": 60,
              "to": to(("bob", 1))}] * 2
    assert run(three, "batch", commands=batch) == {
        "ok": False, "error": "insufficient", "at": 1}
    assert run(three, "balance", account="bob")["balance"] == 0
    split(three)
    assert run(three, "audit")["commands"][-1] == "split"
    run(three, "rename", account="bob", name="ben")
    run(three, "deposit", account="ann", amount=1)
    run(three, "undo")
    assert run(three, "balance", account="ben")["balance"] == 67
    run(three, "undo")
    run(three, "undo")
    assert run(three, "balance", account="bob")["balance"] == 0
    assert run(three, "balance", account="ann")["balance"] == 100


def test_bad_to_in_a_batch_is_refused_in_its_turn(three):
    batch = [{"do": "deposit", "account": "ann", "amount": 1},
             {"do": "split", "from": "ann", "to": [], "amount": 1}]
    assert run(three, "batch", commands=batch) == {
        "ok": False, "error": "bad_command", "at": 1}
    assert run(three, "balance", account="ann")["balance"] == 100
