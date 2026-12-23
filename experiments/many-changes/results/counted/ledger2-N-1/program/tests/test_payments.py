import pytest

# ann and bob, with the helpers of the basic tests.
from test_bank import accepted, refused, run, transfer
from test_days import next_day


def schedule(bank, source="ann", target="bob", amount=10, day=2):
    command = {"do": "schedule", "from": source, "to": target}
    return bank.handle({**command, "amount": amount, "day": day})


def cancel(bank, number):
    return bank.handle({"do": "cancel_payment", "payment": number})


def payments(bank, **fields):
    return bank.handle({"do": "payments", **fields})


def listed(number, source="ann", target="bob", amount=10, day=2):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return {"payment": number, **fields}


def balance(bank, account):
    return run(bank, "balance", account)["balance"]


def failure(number, error):
    return {"payment": number, "error": error}


def test_numbers_and_list_with_highest_first(two_accounts):
    assert schedule(two_accounts) == accepted(payment=1)
    assert schedule(two_accounts, day=5) == accepted(payment=2)
    expected = [listed(2, day=5), listed(1)]
    assert payments(two_accounts) == accepted(payments=expected)
    assert payments(two_accounts, first=1) == accepted(payments=expected[:1])
    assert payments(two_accounts, first=0) == refused("bad_amount")


def test_only_reading_is_not_audited(two_accounts):
    payments(two_accounts)
    assert two_accounts.handle({"do": "audit"})["commands"][-1] == "open"


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, True, "2", None])
def test_day_must_be_later_than_today(two_accounts, day):
    assert schedule(two_accounts, day=day) == refused("bad_day")


def test_error_order(two_accounts):
    assert schedule(two_accounts, amount=0, day=1) == refused("bad_amount")
    assert schedule(two_accounts, "cat", day=1) == refused("bad_day")
    assert schedule(two_accounts, "cat", "cat") == refused("unknown_account")
    assert schedule(two_accounts, "ann", "ann") == refused("same_account")
    run(two_accounts, "close", "bob")
    assert schedule(two_accounts) == refused("closed")
    assert schedule(two_accounts, "ann", "bank") == accepted(payment=1)


def test_frozen_and_money_do_not_matter_yet(two_accounts):
    run(two_accounts, "freeze")
    assert schedule(two_accounts, amount=1000) == accepted(payment=1)


def test_runs_on_its_day_only(two_accounts):
    schedule(two_accounts, day=3)
    assert next_day(two_accounts) == accepted(day=2, failed=[])
    assert balance(two_accounts, "bob") == 0
    assert next_day(two_accounts) == accepted(day=3, failed=[])
    assert balance(two_accounts, "bob") == 10
    entry = run(two_accounts, "history", "bob")["entries"][0]
    assert (entry["kind"], entry["day"]) == ("transfer", 3)
    assert payments(two_accounts) == accepted(payments=[])
    assert cancel(two_accounts, 1) == refused("unknown_payment")


def test_runs_in_number_order_and_drops_the_refused(two_accounts):
    schedule(two_accounts, "bob", "ann", 5)
    schedule(two_accounts, amount=60)
    schedule(two_accounts, amount=60)
    schedule(two_accounts, "bob", "ann", 5)
    failed = [failure(1, "insufficient"), failure(3, "insufficient")]
    assert next_day(two_accounts) == accepted(day=2, failed=failed)
    assert balance(two_accounts, "ann") == 45
    assert payments(two_accounts) == accepted(payments=[])


def test_pays_the_fee(two_accounts):
    two_accounts.handle({"do": "set_fee", "kind": "transfer", "rate": 1000})
    schedule(two_accounts, amount=50)
    next_day(two_accounts)
    assert balance(two_accounts, "ann") == 45
    assert balance(two_accounts, "bank") == 5


def test_frozen_on_the_day(two_accounts):
    schedule(two_accounts)
    run(two_accounts, "freeze", "ann")
    assert next_day(two_accounts)["failed"] == [failure(1, "frozen")]


def test_daily_limit_of_the_new_day_counts(two_accounts):
    run(two_accounts, "set_daily_limit", amount=30)
    transfer(two_accounts, amount=30)
    schedule(two_accounts, amount=20)
    schedule(two_accounts, amount=20)
    assert next_day(two_accounts)["failed"] == [failure(2, "over_daily_limit")]
    assert transfer(two_accounts, amount=11) == refused("over_daily_limit")


def test_cancel(two_accounts):
    schedule(two_accounts)
    assert cancel(two_accounts, 1) == accepted()
    assert cancel(two_accounts, 1) == refused("unknown_payment")
    assert next_day(two_accounts) == accepted(day=2, failed=[])
    assert balance(two_accounts, "bob") == 0
    assert schedule(two_accounts, day=3) == accepted(payment=2)


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_cancel_unknown_payment(two_accounts, number):
    schedule(two_accounts)
    assert cancel(two_accounts, number) == refused("unknown_payment")


@pytest.mark.parametrize("source, target", [("ann", "bob"), ("bob", "ann")])
def test_closing_drops_payments_on_either_side(two_accounts, source, target):
    schedule(two_accounts, source, target)
    schedule(two_accounts, "ann", "bank")
    run(two_accounts, "close", "bob")
    kept = [listed(2, target="bank")]
    assert payments(two_accounts) == accepted(payments=kept)
    assert cancel(two_accounts, 1) == refused("unknown_payment")
    assert next_day(two_accounts) == accepted(day=2, failed=[])


def test_one_undo_takes_back_the_day_and_its_payments(two_accounts):
    schedule(two_accounts)
    next_day(two_accounts)
    assert two_accounts.handle({"do": "audit"})["commands"][-1] == "next_day"
    two_accounts.handle({"do": "undo"})
    assert balance(two_accounts, "bob") == 0
    assert payments(two_accounts) == accepted(payments=[listed(1)])


def test_refused_payment_does_not_refuse_a_batch(two_accounts):
    schedule(two_accounts, amount=101)
    command = {"do": "batch", "commands": [{"do": "next_day"}]}
    day = accepted(day=2, failed=[failure(1, "insufficient")])
    assert two_accounts.handle(command) == accepted(results=[day])


def test_refused_batch_keeps_payments(two_accounts):
    schedule(two_accounts)
    commands = [{"do": "next_day"}, {"do": "cancel_payment", "payment": 1}]
    answer = two_accounts.handle({"do": "batch", "commands": commands})
    assert answer == {**refused("unknown_payment"), "at": 1}
    assert payments(two_accounts) == accepted(payments=[listed(1)])
    assert balance(two_accounts, "bob") == 0
