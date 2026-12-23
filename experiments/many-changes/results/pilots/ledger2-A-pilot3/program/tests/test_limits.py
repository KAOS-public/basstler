import pytest

from helpers import pay, refused
from protocol import COMMANDS


@pytest.fixture
def send(ask_ann):
    ask_ann("open")
    ask_ann("open", "bob")
    return ask_ann


def test_answers_with_the_limit_valid_until_then(send):
    assert send("set_limit", limit=300) == {"ok": True, "before": 0}
    assert send("set_limit", limit=50) == {"ok": True, "before": 300}
    assert send("set_limit", limit=0) == {"ok": True, "before": 50}
    assert send("set_limit", "bob", limit=1) == {"ok": True, "before": 0}


def test_withdraw_down_to_the_limit(send):
    send("set_limit", limit=300)
    assert send("withdraw", amount=100) == {"ok": True, "balance": -100, "left": 200}
    assert send("withdraw", amount=201) == refused("insufficient")
    assert send("withdraw", amount=200) == {"ok": True, "balance": -300, "left": 0}
    assert send("deposit", amount=1) == {"ok": True, "balance": -299}


def test_transfer_down_to_the_limit(send):
    send("deposit", amount=10)
    send("set_limit", limit=300)
    assert pay(send, 311) == refused("insufficient")
    assert pay(send, 110) == {"ok": True, "left": 200}
    assert send("balance") == {"ok": True, "balance": -100}
    assert send("balance", "bob") == {"ok": True, "balance": 110}


def test_limit_belongs_to_one_account(send):
    send("set_limit", limit=300)
    assert send("withdraw", "bob", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit", [99, 0])
def test_limit_too_low_for_the_balance_changes_nothing(send, limit):
    send("set_limit", limit=300)
    send("withdraw", amount=100)
    assert send("set_limit", limit=limit) == refused("insufficient")
    assert send("set_limit", limit=100) == {"ok": True, "before": 300}


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None, [1]])
def test_bad_limit(send, limit):
    assert send("set_limit", limit=limit) == refused("bad_amount")


@pytest.mark.parametrize(
    "account, limit, code",
    [("", -1, "bad_name"), ("eve", -1, "bad_amount"), ("eve", 0, "unknown_account")],
)
def test_order_of_errors(send, account, limit, code):
    assert send("set_limit", account, limit=limit) == refused(code)


def test_frozen_account_accepts_a_limit(send):
    send("freeze")
    assert send("set_limit", limit=5) == {"ok": True, "before": 0}
    assert send("withdraw", amount=1) == refused("frozen")


def test_setting_a_limit_is_not_in_the_history(send):
    send("set_limit", limit=5)
    assert send("history") == {"ok": True, "entries": []}


@pytest.mark.parametrize("do", [do for do in COMMANDS if do.startswith("set_")])
def test_every_set_command_answers_with_before(send, do):
    (value,) = COMMANDS[do].values
    send("deposit", amount=1)  # A minimum has to be there.
    given = "Bo" if value.field == "owner" else 1
    # `kind` is read by set_fee only.
    assert "before" in send(do, kind="withdraw", **{value.field: given})
