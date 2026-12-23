import pytest

from helpers import pay, refused

OK = {"ok": True}


@pytest.fixture
def send(ask_ann):
    """Ann holds 100 and is frozen; Bob holds 50."""
    for name, amount in (("ann", 100), ("bob", 50)):
        ask_ann("open", name)
        ask_ann("deposit", name, amount=amount)
    ask_ann("freeze")
    return ask_ann


def state(send):
    return [
        (send("balance", name), send("history", name)) for name in ("ann", "bob")
    ]


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_repeating_is_accepted(send, do):
    assert send(do) == OK
    assert send(do) == OK


@pytest.mark.parametrize("amount", [1, 1000])
def test_money_cannot_be_withdrawn(send, amount):
    before = state(send)
    assert send("withdraw", amount=amount) == refused("frozen")
    assert state(send) == before


@pytest.mark.parametrize("amount", [1, 101])
def test_transfer_out_of_a_frozen_account_changes_nothing(send, amount):
    before = state(send)
    assert pay(send, amount) == refused("frozen")
    assert state(send) == before


def test_money_can_be_deposited(send):
    assert send("deposit", amount=1) == {"ok": True, "balance": 101}
    assert send("history")["entries"][-1]["amount"] == 1


def test_money_can_be_transferred_in(send):
    assert pay(send, 50, "bob", "ann") == {"ok": True, "left": 0}
    assert send("balance") == {"ok": True, "balance": 150}


def test_transfer_in_still_needs_enough_money(send):
    assert pay(send, 51, "bob", "ann") == refused("insufficient")


def test_scheduled_payment_reaches_a_frozen_account(send):
    send("schedule", **{"from": "bob", "to": "ann", "amount": 5, "day": 2})
    assert send("next_day") == {"ok": True, "day": 2, "failed": []}
    assert send("balance") == {"ok": True, "balance": 105}


def test_frozen_bank_receives_fees(send):
    send("freeze", "bank")
    send("set_fee", kind="withdraw", rate=1000)
    assert send("withdraw", "bob", amount=10)["balance"] == 39
    assert send("balance", "bank") == {"ok": True, "balance": 1}


def test_frozen_bank_cannot_pay_out(send):
    send("freeze", "bank")
    assert pay(send, 1, "bank", "bob") == refused("frozen")


def test_capture_takes_money_out_so_it_is_refused(send):
    send("unfreeze")
    hold = send("hold", amount=10)["hold"]
    send("freeze")
    assert send("capture", hold=hold) == refused("frozen")


def test_captured_money_of_another_can_reach_bank_when_frozen(send):
    send("freeze", "bank")
    hold = send("hold", "bob", amount=10)["hold"]
    assert send("capture", hold=hold) == {"ok": True, "left": 40}


@pytest.mark.parametrize(
    "source, target, amount, code",
    [
        ("ann", "eve", 1, "unknown_account"),
        ("eve", "ann", 1, "unknown_account"),
        ("ann", "ann", 1, "same_account"),
        ("ann", "bob", 0, "bad_amount"),
    ],
)
def test_earlier_errors_come_before_frozen(send, source, target, amount, code):
    assert pay(send, amount, source, target) == refused(code)


def test_everything_else_stays_possible(send):
    assert send("balance") == {"ok": True, "balance": 100}
    assert send("history")["ok"]
    assert send("open") == refused("exists")
    assert send("deposit", "bob", amount=1) == {"ok": True, "balance": 51}


def test_unfreeze_allows_changes_again(send):
    send("unfreeze")
    assert send("withdraw", amount=100) == {"ok": True, "balance": 0, "left": 0}


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize(
    "account, code", [("eve", "unknown_account"), ("  ", "bad_name")]
)
def test_refused_freezing(send, do, account, code):
    assert send(do, account) == refused(code)


def test_blanks_around_name_are_dropped(send):
    assert send("unfreeze", " ann ") == OK
    assert send("deposit", amount=1) == {"ok": True, "balance": 101}
