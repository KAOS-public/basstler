import pytest
from helpers import refused


def set_limit(run, limit, account="ann"):
    return run("set_limit", account=account, limit=limit)


@pytest.fixture
def ann(run):
    """ann holds 100 and has no credit yet."""
    run("open", account="ann")
    run("deposit", account="ann", amount=100)
    return run


def test_answers_with_the_limit_valid_until_then(ann):
    assert set_limit(ann, 300) == {"ok": True, "before": 0}
    assert set_limit(ann, 50, account=" ann ") == {"ok": True, "before": 300}
    assert set_limit(ann, 0) == {"ok": True, "before": 50}


def test_balance_can_go_down_to_minus_the_limit(ann):
    set_limit(ann, 300)
    reply = ann("withdraw", account="ann", amount=150)
    assert reply == {"ok": True, "balance": -50, "left": 250}
    assert ann("withdraw", account="ann", amount=251) == refused("insufficient")
    reply = ann("withdraw", account="ann", amount=250)
    assert reply == {"ok": True, "balance": -300, "left": 0}


def test_transfer_can_use_the_credit(ann):
    ann("open", account="bob")
    set_limit(ann, 300)
    move = {"from": "ann", "to": "bob"}
    assert ann("transfer", amount=401, **move) == refused("insufficient")
    assert ann("transfer", amount=150, **move) == {"ok": True, "left": 250}
    assert ann("balance", account="ann") == {"ok": True, "balance": -50}
    assert ann("balance", account="bob") == {"ok": True, "balance": 150}


def test_limit_too_low_for_the_balance_changes_nothing(ann):
    set_limit(ann, 300)
    ann("withdraw", account="ann", amount=300)
    assert set_limit(ann, 199) == refused("insufficient")
    assert set_limit(ann, 200) == {"ok": True, "before": 300}


@pytest.mark.parametrize("limit", [-1, 1.0, 0.0, True, False, "1", None, [1]])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_limit(ann, account, limit):
    assert set_limit(ann, limit, account) == refused("bad_amount")


def test_name_and_account_errors(run):
    assert set_limit(run, -1, account=" ") == refused("bad_name")
    assert set_limit(run, 0, account="eve") == refused("unknown_account")


def test_frozen_account_can_get_a_limit_but_not_use_it(ann):
    ann("freeze", account="ann")
    assert set_limit(ann, 300) == {"ok": True, "before": 0}
    assert ann("withdraw", account="ann", amount=200) == refused("frozen")


def test_setting_a_limit_is_not_recorded(ann):
    before = ann("history", account="ann")
    assert set_limit(ann, 300)["ok"]
    assert ann("history", account="ann") == before
