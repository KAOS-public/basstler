import pytest

from helpers import pay, refused

OK = {"ok": True}


@pytest.fixture
def send(ask_ann):
    """Ann holds 100, Bob nothing."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=100)
    return ask_ann


def available(send, account="ann"):
    return send("available", account)["available"]


def held(send, account="ann"):
    return [(each["hold"], each["amount"]) for each in send("holds", account)["holds"]]


def test_holds_are_numbered_over_all_accounts(send):
    send("deposit", "bob", amount=5)
    assert send("hold", amount=10) == {"ok": True, "hold": 1}
    assert send("hold", "bob", amount=5) == {"ok": True, "hold": 2}
    send("release", hold=2)
    assert send("hold", amount=20) == {"ok": True, "hold": 3}
    assert held(send) == [(3, 20), (1, 10)]
    assert held(send, "bob") == []
    assert send("holds", first=1)["holds"] == [{"hold": 3, "amount": 20}]


def test_hold_leaves_balance_and_history(send):
    send("hold", amount=60)
    assert send("balance") == {"ok": True, "balance": 100}
    assert len(send("history")["entries"]) == 1
    assert available(send) == 40


def test_credit_limit_can_be_held(send):
    send("set_limit", limit=50)
    assert send("hold", amount=151) == refused("insufficient")
    assert send("hold", amount=150) == {"ok": True, "hold": 1}
    assert available(send) == 0


@pytest.mark.parametrize("do", ["withdraw", "hold", "transfer"])
def test_held_money_cannot_be_used(send, do):
    send("hold", amount=60)
    names = {"from": "ann", "to": "bob"}
    assert send(do, amount=41, **names) == refused("insufficient")
    assert send(do, amount=40, **names)["ok"]
    assert available(send) == 0


def test_left_counts_the_holds(send):
    send("hold", amount=60)
    assert send("withdraw", amount=10)["left"] == 30
    assert pay(send, 10) == {"ok": True, "left": 20}


def test_fee_cannot_use_held_money(send):
    send("set_fee", kind="withdraw", rate=100)
    send("hold", amount=60)
    assert send("withdraw", amount=40) == refused("insufficient")


def test_limit_cannot_drop_below_what_is_held(send):
    send("set_limit", limit=50)
    send("hold", amount=120)
    assert send("set_limit", limit=19) == refused("insufficient")
    assert send("set_limit", limit=20) == {"ok": True, "before": 50}


def test_release_frees_the_money(send):
    send("hold", amount=60)
    assert send("release", hold=1) == OK
    assert available(send) == 100
    assert held(send) == []


def test_capture_takes_the_money_without_fee(send):
    send("set_fee", kind="withdraw", rate=100)
    send("hold", amount=70)
    send("hold", amount=30)
    assert send("capture", hold=1) == {"ok": True, "left": 0}
    assert send("balance") == {"ok": True, "balance": 30}
    assert send("balance", "bank")["balance"] == 0
    entry = send("history")["entries"][-1]
    assert (entry["kind"], entry["amount"]) == ("capture", -70)
    assert held(send) == [(2, 30)]


def test_frozen_account_keeps_its_hold_on_capture(send):
    send("hold", amount=60)
    send("freeze")
    assert send("capture", hold=1) == refused("frozen")
    assert held(send) == [(1, 60)]
    assert send("hold", amount=1) == {"ok": True, "hold": 2}
    assert send("release", hold=2) == OK


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [2, 0, -1, True, 1.0, "1", None, [1], {}])
def test_unknown_hold(send, do, number):
    send("hold", amount=1)
    assert send(do, hold=number) == refused("unknown_hold")
    assert held(send) == [(1, 1)]


@pytest.mark.parametrize("end", ["release", "capture"])
@pytest.mark.parametrize("do", ["release", "capture"])
def test_ended_hold_is_unknown(send, end, do):
    send("hold", amount=100)
    send(end, hold=1)
    assert send(do, hold=1) == refused("unknown_hold")


def test_account_with_a_hold_cannot_be_closed(send):
    send("set_limit", "bob", limit=5)
    send("hold", "bob", amount=5)
    assert send("close", "bob") == refused("not_empty")
    send("release", hold=1)
    assert send("close", "bob") == OK
    assert send("release", hold=1) == refused("unknown_hold")


def test_bank_can_hold_without_end(send):
    assert send("hold", "bank", amount=500) == {"ok": True, "hold": 1}
    assert available(send, "bank") is None
    assert send("capture", hold=1) == {"ok": True, "left": None}
    assert send("balance", "bank")["balance"] == -500


@pytest.mark.parametrize("do", ["hold", "holds", "available"])
def test_unknown_account(send, do):
    assert send(do, "eve", amount=1) == refused("unknown_account")


def test_changing_commands_are_audited(send):
    send("hold", amount=1)
    send("hold", amount=1)
    send("release", hold=1)
    send("capture", hold=2)
    send("holds")
    send("available")
    assert send("audit")["commands"][3:] == ["hold", "hold", "release", "capture"]
