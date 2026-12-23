import pytest

# `run` is a fixture: `ann` holds 1000 cents, `bob` nothing.
from test_fees import balance, ok, refused, run, set_fee, transfer, withdraw
from test_holds import available, hold, set_limit


def set_minimum(run, amount, name="ann"):
    return run("set_minimum", account=name, amount=amount)


def test_it_starts_at_zero_and_answers_the_one_before(run):
    assert set_minimum(run, 200) == ok(before=0)
    assert set_minimum(run, 0) == ok(before=200)


@pytest.mark.parametrize("amount", [-1, 1.5, True, "5", None])
def test_bad_amount_comes_first(run, amount):
    assert set_minimum(run, amount, "eve") == refused("bad_amount")
    assert set_minimum(run, amount, "bank") == refused("bad_amount")


def test_unknown_account_and_bank(run):
    assert set_minimum(run, 1, "eve") == refused("unknown_account")
    assert set_minimum(run, 0, "bank") == refused("reserved")


def test_only_the_owner_may_set_it(run):
    run("set_owner", account="ann", owner="Ann")
    assert set_minimum(run, 2000) == refused("not_allowed")
    command = {"account": "ann", "amount": 1, "by": "Ann"}
    assert run("set_minimum", **command) == ok(before=0)


def test_frozen_account_may_be_given_one(run):
    run("freeze", account="ann")
    assert set_minimum(run, 1) == ok(before=0)


def test_the_account_must_have_it_now(run):
    set_limit(run, 500)
    hold(run, 300)
    assert set_minimum(run, 701) == refused("insufficient")
    assert set_minimum(run, 700) == ok(before=0)
    assert available(run) == ok(available=0)


def test_zero_may_be_set_while_in_debt(run):
    set_limit(run, 100)
    withdraw(run, 1050)
    assert set_minimum(run, 1) == refused("insufficient")
    assert set_minimum(run, 0) == ok(before=0)


@pytest.mark.parametrize("pay", [withdraw, transfer, hold])
def test_it_stays_and_the_credit_does_not_count(run, pay):
    set_limit(run, 500)
    set_minimum(run, 200)
    assert available(run) == ok(available=800)
    assert pay(run, 801) == refused("insufficient")
    assert pay(run, 800)["ok"]


@pytest.mark.parametrize("pay", [withdraw, transfer])
def test_the_fee_cannot_come_out_of_it(run, pay):
    set_fee(run, 1000, pay.__name__)
    set_minimum(run, 900)
    assert pay(run, 91) == refused("insufficient")
    assert pay(run, 90)["ok"]
    assert balance(run, "ann") == 901


def test_credit_counts_again_without_a_minimum(run):
    set_limit(run, 500)
    set_minimum(run, 200)
    set_minimum(run, 0)
    assert available(run) == ok(available=1500)


def test_new_credit_limit_waits_for_the_minimum_to_end(run):
    set_minimum(run, 200)
    assert set_limit(run, 50) == ok(before=0)
    assert available(run) == ok(available=800)


def test_a_due_payment_keeps_it(run):
    set_minimum(run, 900)
    run("schedule", amount=101, to="bob", day=2, **{"from": "ann"})
    failed = [{"payment": 1, "error": "insufficient"}]
    assert run("next_day") == ok(day=2, failed=failed)


def test_an_account_with_one_cannot_be_closed(run):
    set_minimum(run, 1000)
    assert run("close", account="ann") == refused("not_empty")


def test_it_goes_with_a_renamed_account(run):
    set_minimum(run, 200)
    run("rename", account="ann", name="anna")
    assert available(run, "anna") == ok(available=800)


def test_undo_takes_it_back(run):
    set_minimum(run, 200)
    assert run("undo") == ok()
    assert available(run) == ok(available=1000)


def test_a_refused_batch_leaves_none(run):
    commands = [
        {"do": "set_minimum", "account": "ann", "amount": 200},
        {"do": "withdraw", "account": "ann", "amount": 801},
    ]
    assert run("batch", commands=commands) == {**refused("insufficient"), "at": 1}
    assert available(run) == ok(available=1000)
