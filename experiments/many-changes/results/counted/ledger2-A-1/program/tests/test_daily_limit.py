import pytest

from test_accounts import OK, Bank, bank, command, refused  # noqa: F401
from test_closing import close
from test_fees import set_fee, withdraw
from test_history import entry, history
from test_holds import available, capture, free, held, hold
from test_limits import before, set_limit
from test_transfers import balances, funded, transfer  # noqa: F401
from test_undo import UNDO


def set_daily_limit(bank, amount, account="ann"):
    return bank.handle(command("set_daily_limit", account, amount=amount))


def next_day(bank):
    return bank.handle({"do": "next_day"})


def day(number):
    return {"ok": True, "day": number, "failed": []}


OVER = refused("over_daily_limit")


def test_days_count_up_from_one():
    new = Bank()
    assert next_day(new) == day(2)
    assert next_day(new) == day(3)


def test_answers_the_limit_valid_until_then(bank):  # noqa: F811
    assert set_daily_limit(bank, 100) == before(None)
    assert set_daily_limit(bank, 0) == before(100)
    assert set_daily_limit(bank, None) == before(0)
    assert set_daily_limit(bank, None) == before(None)


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, False, "5", [1]])
@pytest.mark.parametrize("account", ["ann", "eve", "bank"])
def test_bad_amount_comes_first(bank, account, amount):  # noqa: F811
    assert set_daily_limit(bank, amount, account) == refused("bad_amount")


@pytest.mark.parametrize("amount", [None, 5])
def test_refused_accounts(bank, amount):  # noqa: F811
    assert set_daily_limit(bank, amount, "eve") == refused("unknown_account")
    assert set_daily_limit(bank, amount, "bank") == refused("reserved")
    close(bank)
    assert set_daily_limit(bank, amount) == refused("closed")


def test_frozen_account_can_get_a_daily_limit(bank):  # noqa: F811
    bank.handle(command("freeze"))
    assert set_daily_limit(bank, 5) == before(None)


def test_all_ways_out_count_together_until_the_next_day(funded):  # noqa: F811
    set_daily_limit(funded, 100)
    hold(funded, 30)
    assert withdraw(funded, 40)["left"] == 60
    assert transfer(funded, amount=30) == {"ok": True, "left": 30}
    assert withdraw(funded, 31) == OVER
    assert transfer(funded, amount=31) == OVER
    assert capture(funded, 1) == {"ok": True, "left": 0}
    assert withdraw(funded, 1) == OVER
    assert balances(funded) == [200, 30]
    next_day(funded)
    assert withdraw(funded, 100)["left"] == 0


def test_money_that_left_before_the_limit_was_set_counts(funded):  # noqa: F811
    withdraw(funded, 100)
    set_daily_limit(funded, 50)
    assert available(funded) == free(0)
    assert withdraw(funded, 1) == OVER
    set_daily_limit(funded, 101)
    assert available(funded) == free(1)
    set_daily_limit(funded, None)
    assert available(funded) == free(200)


def test_money_coming_in_does_not_give_back(funded):  # noqa: F811
    set_daily_limit(funded, 100)
    withdraw(funded, 100)
    funded.handle(command("deposit", amount=100))
    assert withdraw(funded, 1) == OVER


def test_fees_do_not_count(funded):  # noqa: F811
    set_fee(funded, "withdraw", 1000)
    set_daily_limit(funded, 100)
    assert withdraw(funded, 90)["left"] == 10
    assert withdraw(funded, 10)["left"] == 0
    assert balances(funded)[0] == 190


def test_comes_directly_before_insufficient(funded):  # noqa: F811
    set_daily_limit(funded, 100)
    assert withdraw(funded, 301) == OVER
    assert withdraw(funded, 101) == OVER
    set_daily_limit(funded, 1000)
    assert withdraw(funded, 301) == refused("insufficient")
    set_daily_limit(funded, 0)
    funded.handle(command("freeze"))
    assert withdraw(funded, 1) == refused("frozen")


def test_holds_and_overdraft_limits_are_not_restricted(funded):  # noqa: F811
    set_daily_limit(funded, 0)
    assert hold(funded, 300) == held(1)
    assert hold(funded, 1) == refused("insufficient")
    assert capture(funded, 1) == OVER
    assert set_limit(funded, 50) == before(0)


def test_the_bank_has_no_limit(funded):  # noqa: F811
    assert transfer(funded, "bank", "ann", 10**9) == {"ok": True, "left": None}


def test_refused_batch_counts_nothing(funded):  # noqa: F811
    set_daily_limit(funded, 100)
    takes = command("withdraw", amount=60)
    answer = funded.handle({"do": "batch", "commands": [takes, takes]})
    assert answer == {**OVER, "at": 1}
    assert available(funded) == free(100)


def test_undo_takes_back_days_and_what_left(funded):  # noqa: F811
    set_daily_limit(funded, 100)
    withdraw(funded, 100)
    next_day(funded)
    assert funded.handle(UNDO) == OK
    assert withdraw(funded, 1) == OVER
    # Now the withdrawal itself.
    assert funded.handle(UNDO) == OK
    assert available(funded) == free(100)
    assert next_day(funded) == day(2)


def test_history_has_the_day(bank):  # noqa: F811
    bank.handle(command("deposit", amount=5))
    next_day(bank)
    bank.handle(command("deposit", amount=1))
    assert history(bank)["entries"] == [
        entry(1, "deposit", 5, 5),
        entry(2, "deposit", 1, 6, day=2),
    ]
