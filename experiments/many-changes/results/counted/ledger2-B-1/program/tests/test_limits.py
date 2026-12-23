import pytest

from test_accounts import OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, transfer


def set_limit(limit=300, account="ann"):
    return command("set_limit", account, limit=limit)


def test_before_is_the_limit_valid_until_then():
    answers = run(
        command("open"),
        set_limit(300),
        set_limit(50),
        set_limit(50),
        set_limit(0),
        set_limit(7),
    )
    assert [each["before"] for each in answers[1:]] == [0, 300, 50, 50, 0]
    assert answers[1] == {**OK, "before": 0}


def test_balance_can_go_down_to_minus_the_limit():
    answers = run(
        command("open"),
        set_limit(300),
        command("withdraw", amount=100),
        command("withdraw", amount=201),
        command("withdraw", amount=200),
        command("history"),
    )
    assert answers[2:5] == [
        {**OK, "balance": -100, "left": 200},
        refused("insufficient"),
        {**OK, "balance": -300, "left": 0},
    ]
    assert [each["balance"] for each in answers[5]["entries"]] == [-100, -300]


def test_transfer_uses_the_limit_of_the_paying_account():
    answers = run(
        *ANN_AND_BOB,
        set_limit(50),
        transfer(amount=351),
        transfer(amount=350),
        transfer("bob", "ann", 351),
        command("balance"),
    )
    assert answers[4:] == [
        refused("insufficient"),
        {**OK, "left": 0},
        refused("insufficient"),
        {**OK, "balance": -50},
    ]


def test_deposit_is_accepted_while_still_below_zero():
    answer = last(
        command("open"),
        set_limit(10),
        command("withdraw", amount=10),
        command("deposit", amount=1),
    )
    assert answer == {**OK, "balance": -9}


def test_limit_too_low_for_the_balance_changes_nothing():
    answers = run(
        command("open"),
        set_limit(300),
        command("withdraw", amount=200),
        set_limit(199),
        set_limit(200),
    )
    assert answers[3:] == [refused("insufficient"), {**OK, "before": 300}]


def test_limit_can_be_set_on_a_frozen_account():
    answers = run(command("open"), command("freeze"), set_limit(5))
    assert answers[-1] == {**OK, "before": 0}


def test_limit_writes_no_entry_and_uses_no_number():
    answer = last(
        command("open"),
        set_limit(),
        command("deposit", amount=1),
        command("history"),
    )
    assert [each["number"] for each in answer["entries"]] == [1]


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None, [1]])
def test_bad_limit(limit):
    assert last(command("open"), set_limit(limit)) == refused("bad_amount")


def test_bad_limit_comes_before_unknown_account():
    assert run(set_limit(-1)) == [refused("bad_amount")]


@pytest.mark.parametrize("account", ["bob", "", " ann "])
def test_limit_of_a_missing_account(account):
    answer = last(command("open"), set_limit(account=account))
    assert answer == refused("unknown_account")


def test_large_limits_stay_exact():
    big = 10**30 + 1
    answer = last(
        command("open"), set_limit(big), command("withdraw", amount=1)
    )
    assert answer == {**OK, "balance": -1, "left": big - 1}
