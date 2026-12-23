"""The minimum balance: money that must stay in an account."""

from kit import standing, statement

from helpers import ANN, BOB, deposit, refused, set_fee, set_minimum, split, split_done
from helpers import (ANN, BOB, OK, UNDO, NEXT_DAY, available, balance, batch, by, capture, close, deposit, failure, freeze,
                     hold, interest, new_day, refused, release, rename, schedule, set_fee, set_limit, set_minimum, set_owner,
                     transfer, withdraw)


def was(value):
    return {"ok": True, "before": value}


def left(cents):
    return {"ok": True, "left": cents}


setting = statement("set_minimum", '`{"do": "set_minimum", "account": name, "amount": n}` sets the minimum of the account, the '
                                   "amount that must stay in it (`minimum_stays`), and answers "
                                   '`{"ok": true, "before": as `before` says}`. A newly opened account has the minimum 0, which '
                                   "keeps nothing. `amount` is a JSON integer (5.0 and `true` are not) of at least 0, otherwise "
                                   "`bad_amount`. It only looks up the account. For `bank` it is refused with `reserved`. A minimum "
                                   "above 0 that the account does not have now, that is more than balance minus all holds, is refused "
                                   "with `insufficient`; the credit limit and the minimum until now do not count for this, and "
                                   "exactly balance minus holds is accepted. 0 is always accepted, also when the account is in debt. "
                                   "It is accepted on a frozen account. It moves no money and is no entry of a history.")


@setting.case()
def only_money_that_is_there_can_be_kept(run):
    given = run([ANN, deposit(5), set_limit(100), hold(2), set_minimum(4), set_minimum(3), set_minimum(1), set_minimum(3)])
    assert given[4:] == [refused("insufficient"), was(0), was(3), was(1)]


@setting.case()
def zero_is_accepted_in_debt(run):
    given = run([ANN, set_limit(5), withdraw(5), set_minimum(1), set_minimum(0)])
    assert given[-2:] == [refused("insufficient"), was(0)]


@setting.case()
def bank_and_bad_amounts_are_refused(run):
    bad = [-1, 1.5, 5.0, True, "5", None]
    given = run([ANN, *map(set_minimum, bad), set_minimum(0, "bank"), set_minimum(-1, "bank")])
    assert given[1:] == [*[refused("bad_amount")] * len(bad), refused("reserved"), refused("bad_amount")]


@setting.case()
def a_frozen_account_gets_one(run):
    assert run([ANN, deposit(5), freeze(), set_minimum(5)])[-1] == was(0)


keeping = standing("minimum_stays", "While the minimum of an account (`set_minimum`) is above 0, its credit limit does not count, "
                                    "and the account has enough money only for what leaves at least the minimum: every command, "
                                    "also those added later, that takes money out of it or sets money of it aside is refused with "
                                    "`insufficient` when balance minus all holds would then be below the minimum; exactly the "
                                    "minimum is accepted. Fees count here: they must not eat into the minimum. What can still be "
                                    "taken out (`left`, `available`) is balance minus minimum minus holds. Money on hold was set "
                                    "aside above the minimum, so `capture` of it is not refused for the minimum. With the minimum "
                                    "back at 0 the credit limit counts again. An account with a minimum above 0 cannot be closed "
                                    "(`not_empty`).")


@keeping.case("set_minimum", "withdraw", "set_limit")
def it_stays_and_the_credit_does_not_count(run):
    given = run([ANN, deposit(10), set_limit(100), set_minimum(4), withdraw(7), withdraw(6), withdraw(1), set_minimum(0),
                 withdraw(104)])
    assert given[4:7] == [refused("insufficient"), {"ok": True, "balance": 4, "left": 0}, refused("insufficient")]
    assert given[-1] == {"ok": True, "balance": -100, "left": 0}


@keeping.case("set_minimum", "transfer", "set_fee")
def transfer_and_fee_leave_it(run):
    given = run([ANN, BOB, deposit(10), set_minimum(5), set_fee(10000, "transfer"), transfer(3), transfer(2)])
    assert given[-2:] == [refused("insufficient"), left(1)]


@keeping.case("set_minimum", "hold", "available", "capture", "release")
def holds_are_made_above_it(run):
    given = run([ANN, deposit(10), set_limit(100), set_minimum(4), hold(7), hold(6), available(), capture(), balance()])
    assert given[4:] == [refused("insufficient"), {"ok": True, "hold": 1}, {"ok": True, "available": 0}, left(0),
                         {"ok": True, "balance": 4}]
    assert run([ANN, deposit(5), set_minimum(4), hold(1), release(), available()])[-1] == {"ok": True, "available": 1}


@keeping.case("set_minimum", "close")
def it_keeps_the_account_open(run):
    given = run([ANN, deposit(5), set_minimum(5), close(), set_minimum(0), withdraw(5), close()])
    assert [given[3], given[-1]] == [refused("not_empty"), OK]


@keeping.case("set_minimum", "schedule", "next_day")
def a_planned_payment_leaves_it(run):
    given = run([ANN, BOB, deposit(5), set_limit(9), set_minimum(5), schedule(1), NEXT_DAY])
    assert given[-1] == new_day(2, failure(1, "insufficient"))


@keeping.case("set_minimum", "rename", "undo", "batch")
def it_goes_with_the_account_and_can_be_taken_back(run):
    given = run([ANN, deposit(5), set_minimum(5), rename(), withdraw(1, "anna"), batch(set_minimum(0, "anna"), withdraw(9, "anna")),
                 withdraw(1, "anna"), UNDO, UNDO, withdraw(1, "ann")])
    assert [given[4], given[6]] == [refused("insufficient")] * 2
    assert given[-1] == {"ok": True, "balance": 4, "left": 4}


@keeping.case("set_minimum", "interest")
def interest_still_reaches_the_account(run):
    given = run([ANN, deposit(100), set_minimum(100), interest(100), available()])
    assert given[-1] == {"ok": True, "available": 1}


for other in ("open", "deposit"):
    keeping.exempt_command(other, "it takes no money out of an account and sets none aside")
for other in ("balance", "history", "audit", "accounts", "total", "holds", "payments"):
    keeping.exempt_command(other, "it only reads and does not say what can be taken out")
for other in ("freeze", "unfreeze", "set_daily_limit", "cancel_payment"):
    keeping.exempt_command(other, "it moves no money and does not change the minimum or what can be taken out")
keeping.exempt_command("set_owner", "it moves no money and does not change the minimum or what can be taken out")


@keeping.case("split", "set_minimum")
def a_split_and_its_fee_leave_the_minimum(run):
    given = run([ANN, BOB, deposit(20), set_minimum(9), set_fee(1000, "transfer"), split(11, ("bob", 1)),
                 split(10, ("bob", 1))])
    assert given[-2:] == [refused("insufficient"), split_done([10], 0)]


from helpers import summary


keeping.exempt_command("summary", "it only reads and does not say what can be taken out")
