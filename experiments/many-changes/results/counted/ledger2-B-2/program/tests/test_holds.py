import pytest

from tests.answers import ok, refused


@pytest.fixture
def ann(send):
    """A bank where ann has 500, of which 100 are on hold 1."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)
    assert send("hold", account="ann", amount=100) == ok(hold=1)
    return send


def rows(*pairs):
    return [{"hold": number, "amount": amount} for number, amount in pairs]


def test_hold_keeps_balance_and_lowers_available(ann):
    assert ann("balance", account="ann") == ok(balance=500)
    assert ann("available", account="ann") == ok(available=400)
    assert len(ann("history", account="ann")["entries"]) == 1
    assert ann("total") == ok(total=500)


def test_numbers_run_over_all_accounts_and_list_highest_first(ann):
    ann("deposit", account="bob", amount=10)
    assert ann("hold", account="bob", amount=10) == ok(hold=2)
    assert ann("hold", account="ann", amount=20) == ok(hold=3)
    assert ann("holds", account="ann") == ok(holds=rows((3, 20), (1, 100)))
    assert ann("holds", account="ann", first=1) == ok(holds=rows((3, 20)))
    assert ann("holds", account="ann", first=0) == refused("bad_amount")


def test_release_frees_the_money(ann):
    assert ann("release", hold=1) == ok()
    assert ann("available", account="ann") == ok(available=500)
    assert ann("holds", account="ann") == ok(holds=[])
    assert ann("hold", account="ann", amount=1) == ok(hold=2)


def test_capture_takes_the_money_without_fee(ann):
    ann("set_fee", kind="withdraw", rate=1000)
    ann("set_fee", kind="transfer", rate=1000)
    assert ann("capture", hold=1, account="bob", amount=1) == ok(left=400)
    assert ann("balance", account="ann") == ok(balance=400)
    assert ann("balance", account="bank") == ok(balance=0)
    assert ann("history", account="ann")["entries"][-1] == {
        "number": 2, "kind": "capture", "amount": -100, "balance": 400, "day": 1,
    }


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [2, 0, -1, True, 1.0, "1", None, [1]])
def test_unknown_hold(ann, do, number):
    assert ann(do, hold=number) == refused("unknown_hold")
    assert ann("available", account="ann") == ok(available=400)


@pytest.mark.parametrize("end", ["release", "capture"])
@pytest.mark.parametrize("again", ["release", "capture"])
def test_ended_hold_is_unknown(ann, end, again):
    ann(end, hold=1)
    assert ann(again, hold=1) == refused("unknown_hold")


@pytest.mark.parametrize("do, values", [
    ("withdraw", {"account": "ann", "amount": 401}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 401}),
    ("hold", {"account": "ann", "amount": 401}),
])
def test_held_money_cannot_be_used(ann, do, values):
    assert ann(do, **values) == refused("insufficient")
    assert ann(do, **{**values, "amount": 400})["ok"] is True


def test_fee_cannot_come_out_of_held_money(ann):
    ann("set_fee", kind="withdraw", rate=100)
    assert ann("withdraw", account="ann", amount=397) == refused("insufficient")
    assert ann("withdraw", account="ann", amount=396) == ok(balance=100, left=0)


def test_limit_counts_and_cannot_be_lowered_below_holds(ann):
    ann("set_limit", account="ann", limit=50)
    assert ann("hold", account="ann", amount=450) == ok(hold=2)
    assert ann("set_limit", account="ann", limit=49) == refused("insufficient")
    assert ann("capture", hold=2) == ok(left=0)
    assert ann("capture", hold=1) == ok(left=0)
    assert ann("balance", account="ann") == ok(balance=-50)


def test_account_with_hold_cannot_be_closed(send):
    send("open", account="ann")
    send("set_limit", account="ann", limit=5)
    send("hold", account="ann", amount=5)
    assert send("close", account="ann") == refused("not_empty")
    send("release", hold=1)
    assert send("close", account="ann") == ok()
    assert send("release", hold=1) == refused("unknown_hold")


@pytest.mark.parametrize("do, values", [
    ("hold", {"amount": 1}),
    ("holds", {}),
    ("available", {}),
])
def test_refusals_for_account(send, do, values):
    assert send(do, account="eve", **values) == refused("unknown_account")
    send("open", account="ann")
    assert send(do, account=" ann", **values) == refused("unknown_account")
    send("close", account="ann")
    assert send(do, account="ann", **values) == refused("closed")


def test_bad_amount_comes_first(send):
    assert send("hold", account="eve", amount=0) == refused("bad_amount")


def test_frozen_account_can_hold_and_release_but_not_capture(ann):
    ann("freeze", account="ann")
    assert ann("hold", account="ann", amount=5) == ok(hold=2)
    assert ann("release", hold=2) == ok()
    assert ann("capture", hold=1) == refused("frozen")
    assert ann("holds", account="ann") == ok(holds=rows((1, 100)))
    assert ann("available", account="ann") == ok(available=400)


def test_bank_never_runs_short(send):
    assert send("hold", account="bank", amount=7) == ok(hold=1)
    assert send("available", account="bank") == ok(available=None)
    assert send("set_limit", account="bank", limit=0) == ok(before=0)
    assert send("capture", hold=1) == ok(left=None)
    assert send("balance", account="bank") == ok(balance=-7)


def test_audit_lists_only_changing_commands(ann):
    ann("holds", account="ann")
    ann("available", account="ann")
    ann("release", hold=9)
    ann("capture", hold=1)
    ann("hold", account="ann", amount=1)
    ann("release", hold=2)
    assert ann("audit")["commands"][-4:] == ["hold", "capture", "hold", "release"]
