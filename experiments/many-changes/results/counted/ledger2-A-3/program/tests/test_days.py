import pytest

# `run` is a fixture: `ann` holds 1000 cents, `bob` nothing.
from test_fees import balance, ok, refused, run, set_fee, transfer, withdraw


def limit(run, amount, name="ann"):
    return run("set_daily_limit", account=name, amount=amount)


def next_day(run):
    return run("next_day")


def days_of(run, name):
    return [entry["day"] for entry in run("history", account=name)["entries"]]


def test_days_are_counted_from_one(run):
    assert next_day(run) == ok(day=2, failed=[])
    assert next_day(run) == ok(day=3, failed=[])


def test_history_has_the_day_of_each_entry(run):
    set_fee(run, 1000)
    next_day(run)
    withdraw(run, 100)
    next_day(run)
    transfer(run, 100)
    assert days_of(run, "ann") == [1, 2, 2, 3]
    assert days_of(run, "bank") == [2]
    assert days_of(run, "bob") == [3]


def test_answers_with_the_limit_valid_before(run):
    assert limit(run, 5) == ok(before=None)
    assert limit(run, 0) == ok(before=5)
    assert limit(run, None) == ok(before=0)
    assert limit(run, 1) == ok(before=None)


@pytest.mark.parametrize("amount", [-1, 1.5, True, False, "5", []])
def test_bad_amount_comes_first(run, amount):
    assert limit(run, amount, "eve") == refused("bad_amount")


def test_refused_accounts(run):
    assert limit(run, 1, "eve") == refused("unknown_account")
    assert limit(run, 1, "bank") == refused("reserved")
    assert limit(run, None, "bank") == refused("reserved")
    run("close", account="bob")
    assert limit(run, 1, "bob") == refused("closed")


def test_frozen_account_may_be_given_a_limit(run):
    run("freeze", account="ann")
    assert limit(run, 1) == ok(before=None)
    assert withdraw(run, 2) == refused("frozen")


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_all_payments_of_a_day_count_together(run, pay):
    limit(run, 100)
    assert withdraw(run, 30)["ok"]
    assert transfer(run, 30)["ok"]
    assert pay(run, 41) == refused("over_daily_limit")
    assert pay(run, 40)["ok"]
    assert pay(run, 1) == refused("over_daily_limit")
    next_day(run)
    assert pay(run, 100)["ok"]


def test_payments_before_the_limit_was_set_count(run):
    withdraw(run, 80)
    limit(run, 100)
    assert withdraw(run, 21) == refused("over_daily_limit")
    assert withdraw(run, 20)["ok"]


def test_no_limit_again(run):
    limit(run, 0)
    assert withdraw(run, 1) == refused("over_daily_limit")
    limit(run, None)
    assert withdraw(run, 1000)["ok"]


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_fees_do_not_count(run, pay):
    set_fee(run, 1000, pay.__name__)
    limit(run, 200)
    assert pay(run, 100)["ok"]
    assert pay(run, 100)["ok"]
    assert balance(run, "ann") == 780


def test_holding_does_not_count_but_capturing_does(run):
    limit(run, 100)
    assert run("hold", account="ann", amount=101) == ok(hold=1)
    assert run("capture", hold=1) == refused("over_daily_limit")
    assert balance(run, "ann") == 1000
    limit(run, 101)
    assert run("capture", hold=1)["ok"]
    assert withdraw(run, 1) == refused("over_daily_limit")


def test_incoming_money_does_not_free_the_limit(run):
    limit(run, 10)
    withdraw(run, 10)
    run("deposit", account="ann", amount=10)
    assert withdraw(run, 1) == refused("over_daily_limit")


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_comes_directly_before_insufficient(run, pay):
    limit(run, 10)
    assert pay(run, 1001) == refused("over_daily_limit")


def test_available_does_not_count_the_limit(run):
    limit(run, 10)
    assert run("available", account="ann") == ok(available=1000)
    assert withdraw(run, 10) == ok(balance=990, left=990)


def test_refused_payments_do_not_count(run):
    limit(run, 2000)
    assert withdraw(run, 1500) == refused("insufficient")
    assert withdraw(run, 1000)["ok"]


def test_undo_gives_back_the_day_and_what_was_spent(run):
    limit(run, 10)
    withdraw(run, 10)
    next_day(run)
    run("undo")
    assert withdraw(run, 1) == refused("over_daily_limit")
    run("undo")
    assert withdraw(run, 10)["ok"]


def test_a_refused_batch_takes_back_the_day(run):
    limit(run, 10)
    withdraw(run, 10)
    spend = {"do": "withdraw", "account": "ann", "amount": 11}
    reply = run("batch", commands=[{"do": "next_day"}, spend])
    assert reply == {**refused("over_daily_limit"), "at": 1}
    assert next_day(run) == ok(day=2, failed=[])
