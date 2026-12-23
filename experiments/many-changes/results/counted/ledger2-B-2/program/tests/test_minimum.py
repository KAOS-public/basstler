import pytest

from tests.answers import command, ok, refused


@pytest.fixture
def kept(send):
    """A bank where ann has 500, a credit limit of 300 and a minimum of 200."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)
    send("set_limit", account="ann", limit=300)
    send("set_minimum", account="ann", amount=200)
    return send


def test_answers_the_minimum_valid_until_then(kept):
    assert kept("set_minimum", account="ann", amount=500) == ok(before=200)
    assert kept("set_minimum", account="ann", amount=0) == ok(before=500)
    assert kept("set_minimum", account="bob", amount=0) == ok(before=0)


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, "5", None, []])
def test_bad_amount_comes_first(kept, amount):
    assert kept("set_minimum", account="nobody", amount=amount) == refused("bad_amount")


def test_refused_accounts(kept):
    assert kept("set_minimum", account="eve", amount=0) == refused("unknown_account")
    assert kept("set_minimum", account="bank", amount=0) == refused("reserved")
    kept("close", account="bob")
    assert kept("set_minimum", account="bob", amount=0) == refused("closed")


def test_needs_the_owner(kept):
    kept("set_owner", account="ann", owner="Ann")
    assert kept("set_minimum", account="ann", amount=999) == refused("not_allowed")
    assert kept("set_minimum", account="ann", amount=1, by="Ann") == ok(before=200)


def test_minimum_the_account_does_not_have(kept):
    kept("hold", account="ann", amount=100)
    assert kept("set_minimum", account="ann", amount=401) == refused("insufficient")
    assert kept("set_minimum", account="ann", amount=400) == ok(before=200)


def test_zero_is_accepted_on_an_overdrawn_account(kept):
    kept("set_minimum", account="ann", amount=0)
    kept("withdraw", account="ann", amount=600)
    assert kept("set_minimum", account="ann", amount=1) == refused("insufficient")
    assert kept("set_minimum", account="ann", amount=0) == ok(before=0)


def test_takings_leave_the_minimum_and_ignore_the_limit(kept):
    assert kept("available", account="ann") == ok(available=300)
    assert kept("withdraw", account="ann", amount=301) == refused("insufficient")
    assert kept("hold", account="ann", amount=301) == refused("insufficient")
    move = {"from": "ann", "to": "bob"}
    assert kept("transfer", amount=301, **move) == refused("insufficient")
    assert kept("hold", account="ann", amount=100) == ok(hold=1)
    assert kept("transfer", amount=100, **move) == ok(left=100)
    assert kept("capture", hold=1) == ok(left=100)
    assert kept("withdraw", account="ann", amount=100) == ok(balance=200, left=0)


def test_fee_must_fit_above_the_minimum(kept):
    kept("set_fee", kind="withdraw", rate=100)
    assert kept("withdraw", account="ann", amount=300) == refused("insufficient")
    assert kept("withdraw", account="ann", amount=297) == ok(balance=200, left=0)


def test_planned_payment_keeps_the_minimum(kept):
    kept("schedule", **{"from": "ann", "to": "bob", "amount": 301, "day": 2})
    assert kept("next_day") == ok(day=2, failed=[{"payment": 1, "error": "insufficient"}])


def test_limit_counts_again_without_a_minimum(kept):
    assert kept("set_limit", account="ann", limit=0) == ok(before=300)
    kept("set_limit", account="ann", limit=300)
    kept("set_minimum", account="ann", amount=0)
    assert kept("available", account="ann") == ok(available=800)


def test_cannot_be_closed(kept):
    assert kept("close", account="ann") == refused("not_empty")


def test_moves_with_a_renamed_account(kept):
    kept("rename", account="ann", name="eve")
    kept("open", account="ann")
    assert kept("available", account="eve") == ok(available=300)
    assert kept("set_minimum", account="ann", amount=0) == ok(before=0)


def test_refused_batch_and_undo_bring_back_the_minimum(kept):
    change = command("set_minimum", account="ann", amount=0)
    bad = command("withdraw", account="bob", amount=1)
    assert kept("batch", commands=[change, bad])["error"] == "insufficient"
    assert kept("available", account="ann") == ok(available=300)
    kept("set_minimum", account="ann", amount=50)
    assert kept("audit")["commands"][-1] == "set_minimum"
    kept("undo")
    assert kept("available", account="ann") == ok(available=300)
