import pytest
from helpers import OK, balance, refused, transfer


def hold(run, amount, account="ann"):
    return run("hold", account=account, amount=amount)


def available(run, account="ann"):
    return run("available", account=account)["available"]


def test_hold_is_numbered_over_all_accounts_and_moves_no_money(ann):
    ann("deposit", account="bob", amount=10)
    history = ann("history", account="ann")
    assert hold(ann, 100, " ann ") == {"ok": True, "hold": 1}
    assert hold(ann, 10, "bob") == {"ok": True, "hold": 2}
    assert hold(ann, 401) == refused("insufficient")
    assert hold(ann, 400) == {"ok": True, "hold": 3}
    assert balance(ann) == 500
    assert available(ann) == 0
    assert ann("history", account="ann") == history


def test_holds_lists_the_running_ones_highest_first(ann):
    for amount in (10, 20, 30):
        hold(ann, amount)
    ann("release", hold=2)
    listed = [{"hold": 3, "amount": 30}, {"hold": 1, "amount": 10}]
    assert ann("holds", account="ann") == {"ok": True, "holds": listed}
    assert ann("holds", account="ann", first=1)["holds"] == listed[:1]
    assert ann("holds", account="ann", first=0) == refused("bad_amount")
    assert ann("holds", account="bob") == {"ok": True, "holds": []}


def test_available_counts_the_credit_limit(ann):
    ann("set_limit", account="ann", limit=100)
    hold(ann, 250)
    assert ann("available", account="ann") == {"ok": True, "available": 350}


def test_release_frees_the_money(ann):
    hold(ann, 100)
    assert ann("release", hold=1) == OK
    assert available(ann) == 500
    assert balance(ann) == 500


def test_capture_takes_the_money_without_fee(ann):
    ann("set_fee", kind="withdraw", rate=1000)
    ann("set_fee", kind="transfer", rate=1000)
    hold(ann, 100)
    hold(ann, 50)
    assert ann("capture", hold=1) == {"ok": True, "left": 350}
    assert balance(ann) == 400
    assert balance(ann, "bank") == 0
    last = ann("history", account="ann")["entries"][-1]
    assert (last["kind"], last["amount"], last["balance"]) == ("capture", -100, 400)


def test_all_money_on_hold_can_be_captured_from_credit(ann):
    ann("set_limit", account="ann", limit=100)
    hold(ann, 600)
    assert ann("capture", hold=1) == {"ok": True, "left": 0}
    assert balance(ann) == -100


@pytest.mark.parametrize("end", ["release", "capture"])
@pytest.mark.parametrize("number", [1, 2, 0, -1, True, 1.0, "1", None, [1]])
def test_unknown_or_ended_hold(ann, end, number):
    hold(ann, 100)
    ann(end, hold=1)
    before = balance(ann)
    assert ann("release", hold=number) == refused("unknown_hold")
    assert ann("capture", hold=number) == refused("unknown_hold")
    assert balance(ann) == before


@pytest.mark.parametrize("number", [True, 1.0, "1"])
def test_only_a_whole_number_names_a_running_hold(ann, number):
    hold(ann, 100)
    assert ann("capture", hold=number) == refused("unknown_hold")
    assert available(ann) == 400


def test_held_money_cannot_be_used_otherwise(ann):
    hold(ann, 400)
    assert ann("withdraw", account="ann", amount=101) == refused("insufficient")
    assert transfer(ann, "ann", "bob", 101) == refused("insufficient")
    reply = ann("withdraw", account="ann", amount=60)
    assert reply == {"ok": True, "balance": 440, "left": 40}
    assert transfer(ann, "ann", "bob", 40) == {"ok": True, "left": 0}


def test_fee_cannot_use_held_money(ann):
    ann("set_fee", kind="withdraw", rate=1000)
    hold(ann, 400)
    assert ann("withdraw", account="ann", amount=100) == refused("insufficient")


def test_limit_cannot_be_lowered_below_what_holds_need(ann):
    ann("set_limit", account="ann", limit=100)
    hold(ann, 550)
    assert ann("set_limit", account="ann", limit=49) == refused("insufficient")
    assert ann("set_limit", account="ann", limit=50) == {"ok": True, "before": 100}


def test_account_with_a_hold_cannot_be_closed(ann):
    ann("set_limit", account="bob", limit=10)
    hold(ann, 10, "bob")
    assert ann("close", account="bob") == refused("not_empty")
    ann("release", hold=1)
    assert ann("close", account="bob") == OK


def test_bank_never_runs_short(run):
    assert hold(run, 100, "bank") == {"ok": True, "hold": 1}
    assert run("available", account="bank") == {"ok": True, "available": None}
    assert run("capture", hold=1) == {"ok": True, "left": None}
    assert balance(run, "bank") == -100


def test_frozen_account_can_hold_and_release_but_not_capture(ann):
    ann("freeze", account="ann")
    assert hold(ann, 100)["ok"]
    assert ann("capture", hold=1) == refused("frozen")
    assert available(ann) == 400
    assert ann("release", hold=1) == OK


@pytest.mark.parametrize(
    "do, fields",
    [("hold", {"amount": 1}), ("holds", {}), ("available", {})],
)
@pytest.mark.parametrize(
    "account, code",
    [(" ", "bad_name"), ("eve", "unknown_account"), ("bob", "closed")],
)
def test_account_errors(ann, do, fields, account, code):
    ann("close", account="bob")
    assert ann(do, account=account, **fields) == refused(code)


def test_bad_amount_comes_before_unknown_account(run):
    assert hold(run, 0, "eve") == refused("bad_amount")


def test_audit_lists_only_the_commands_that_do_not_read(ann):
    hold(ann, 1)
    hold(ann, 1)
    ann("holds", account="ann")
    ann("available", account="ann")
    ann("release", hold=1)
    ann("capture", hold=2)
    ann("capture", hold=2)
    commands = ann("audit")["commands"]
    assert commands[-4:] == ["hold", "hold", "release", "capture"]
