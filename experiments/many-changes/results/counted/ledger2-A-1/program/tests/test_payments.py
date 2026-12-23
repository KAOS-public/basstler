import pytest

from bank import Bank


def do(bank, name, **fields):
    return bank.handle({"do": name, **fields})


def schedule(bank, source="ann", target="bob", amount=100, day=2):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return do(bank, "schedule", **fields)


def numbers(bank, **fields):
    return [each["payment"] for each in do(bank, "payments", **fields)["payments"]]


def balance(bank, account):
    return do(bank, "balance", account=account)["balance"]


def refused(error):
    return {"ok": False, "error": error}


@pytest.fixture
def bank():
    bank = Bank()
    for name in ("ann", "bob"):
        do(bank, "open", account=name)
    do(bank, "deposit", account="ann", amount=150)
    return bank


def test_schedule_numbers_and_lists_highest_first(bank):
    assert schedule(bank, day=3) == {"ok": True, "payment": 1}
    assert schedule(bank, amount=7) == {"ok": True, "payment": 2}
    assert do(bank, "payments")["payments"] == [
        {"payment": 2, "from": "ann", "to": "bob", "amount": 7, "day": 2},
        {"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3},
    ]
    assert numbers(bank, first=1) == [2]
    assert do(bank, "payments", first=0) == refused("bad_amount")
    assert balance(bank, "ann") == 150


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, True, "2", None])
def test_day_must_be_later_than_today(bank, day):
    assert schedule(bank, day=day) == refused("bad_day")


def test_order_of_errors(bank):
    assert schedule(bank, amount=0, day=1) == refused("bad_amount")
    assert schedule(bank, source="eve", day=1) == refused("bad_day")
    assert schedule(bank, source="eve", target="eve") == refused("unknown_account")
    assert schedule(bank, target="ann") == refused("same_account")
    do(bank, "close", account="bob")
    assert schedule(bank) == refused("closed")
    assert schedule(bank, source="bob", target="bob") == refused("same_account")
    assert schedule(bank, source="ann", target="bank")["payment"] == 1


def test_frozen_and_missing_money_do_not_matter_yet(bank):
    do(bank, "freeze", account="ann")
    assert schedule(bank, amount=1000)["ok"]


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", [1], None])
def test_cancel_unknown_payment(bank, number):
    schedule(bank)
    answer = do(bank, "cancel_payment", payment=number)
    assert answer == refused("unknown_payment")


def test_cancelled_payment_does_not_run(bank):
    schedule(bank)
    assert do(bank, "cancel_payment", payment=1) == {"ok": True}
    assert do(bank, "cancel_payment", payment=1) == refused("unknown_payment")
    assert do(bank, "next_day") == {"ok": True, "day": 2, "failed": []}
    assert balance(bank, "bob") == 0


def test_payment_runs_on_its_day(bank):
    schedule(bank, day=3)
    do(bank, "next_day")
    assert balance(bank, "bob") == 0
    assert do(bank, "next_day") == {"ok": True, "day": 3, "failed": []}
    assert balance(bank, "bob") == 100
    assert numbers(bank) == []
    assert do(bank, "cancel_payment", payment=1) == refused("unknown_payment")
    entry = do(bank, "history", account="bob")["entries"][0]
    assert (entry["kind"], entry["day"]) == ("transfer", 3)


def test_refused_payments_are_dropped_and_answered_in_order(bank):
    for amount in (100, 100, 50, 1):
        schedule(bank, amount=amount)
    assert do(bank, "next_day")["failed"] == [
        {"payment": 2, "error": "insufficient"},
        {"payment": 4, "error": "insufficient"},
    ]
    assert balance(bank, "bob") == 150
    assert numbers(bank) == []


def test_payment_from_frozen_account_fails(bank):
    schedule(bank)
    do(bank, "freeze", account="ann")
    assert do(bank, "next_day")["failed"] == [{"payment": 1, "error": "frozen"}]


def test_payment_costs_fee_and_counts_for_new_day(bank):
    do(bank, "set_fee", kind="transfer", rate=1000)
    do(bank, "set_daily_limit", account="ann", amount=100)
    do(bank, "withdraw", account="ann", amount=10)
    schedule(bank)
    schedule(bank, amount=1)
    assert do(bank, "next_day")["failed"] == [
        {"payment": 2, "error": "over_daily_limit"}
    ]
    assert balance(bank, "ann") == 30
    assert balance(bank, "bank") == 10


@pytest.mark.parametrize("closed", ["bob", "cat"])
def test_closing_either_side_drops_payments(bank, closed):
    do(bank, "open", account="cat")
    schedule(bank, source="cat", target="bob")
    schedule(bank)
    do(bank, "close", account=closed)
    assert numbers(bank) == ([] if closed == "bob" else [2])
    assert do(bank, "cancel_payment", payment=1) == refused("unknown_payment")
    assert do(bank, "next_day")["failed"] == []


def test_undo_brings_payments_back(bank):
    schedule(bank)
    do(bank, "next_day")
    do(bank, "undo")
    assert numbers(bank) == [1]
    assert balance(bank, "bob") == 0
    do(bank, "undo")
    assert schedule(bank)["payment"] == 1


def test_refused_batch_takes_back_payments(bank):
    schedule(bank)
    commands = [{"do": "next_day"}, {"do": "cancel_payment", "payment": 1}]
    assert do(bank, "batch", commands=commands)["at"] == 1
    assert numbers(bank) == [1]
    assert balance(bank, "bob") == 0


def test_audit_keeps_only_given_commands(bank):
    schedule(bank)
    do(bank, "next_day")
    do(bank, "payments")
    assert do(bank, "audit", first=2)["commands"] == ["open", "open"]
    commands = do(bank, "audit")["commands"]
    assert commands[-2:] == ["schedule", "next_day"]
