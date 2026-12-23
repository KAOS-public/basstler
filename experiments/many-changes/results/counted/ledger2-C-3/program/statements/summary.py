"""The summary of one day."""

from kit import standing, statement

from helpers import (ANN, BOB, CAT, NEXT_DAY, OK, UNDO, audit, balance, batch, by, cancel, capture, close, deposit, done,
                     freeze, history, hold, interest, payments, refused, release, rename, schedule, set_fee, set_limit,
                     set_minimum, set_owner, split, transfer, unfreeze, withdraw, available, holds, accounts, TOTAL,
                     daily_limit, summary, line, told)


summing = statement("summary", '`{"do": "summary", "day": d}` answers `{"ok": true, "accounts": [...]}`: one '
                               '`{"account": name, "start": cents, "in": cents, "out": cents, "fees": cents, "end": cents}` '
                               "and nothing more for every account that is not closed now (`closed_not_listed`), `bank` "
                               "among them, with the name it has now, in the order of `account_order`. That includes accounts "
                               "without entries on that day and accounts opened after it. `start` is the balance before the "
                               "first entry of day d and `end` the balance after the last; without an entry on that day both "
                               "are the balance the account had then (0 if it had no entry yet). Both can be negative. "
                               "`in`, `out` and `fees` are as `day_totals` says. `d` must be a JSON integer (5.0 and `true` "
                               "are not) from 1 up to today (`next_day`), today included, otherwise `bad_day`. It only reads "
                               "and can carry `first` (`first`).")


@summing.case()
def sums_up_a_day_for_every_account(run):
    given = run([ANN, deposit(100), BOB, NEXT_DAY, set_fee(1000, "transfer"), deposit(50), transfer(30), NEXT_DAY,
                 summary(2)])
    assert given[-1] == told(line("bank", came_in=3, end=3), line("ann", 100, 50, 30, 3, 117),
                             line("bob", came_in=30, end=30))


@summing.case()
def a_day_without_entries_keeps_the_balance_of_then(run):
    given = run([ANN, summary(1), NEXT_DAY, deposit(5), NEXT_DAY, NEXT_DAY, deposit(2), BOB, summary(1), summary(3)])
    assert given[1] == told(line("bank"), line("ann"))
    assert given[-2:] == [told(line("bank"), line("ann"), line("bob")),
                          told(line("bank"), line("ann", 5, end=5), line("bob"))]


@summing.case()
def balances_can_be_negative(run):
    given = run([withdraw(9, "bank"), NEXT_DAY, summary(1), summary(2)])
    assert given[-2:] == [told(line("bank", out=9, end=-9)), told(line("bank", -9, end=-9))]


@summing.case()
def only_days_up_to_today(run):
    bad = [0, -1, 3, 1.0, True, "1", None]
    given = run([NEXT_DAY, *map(summary, bad), summary(1), summary(2)])
    assert given[1:] == [*[refused("bad_day")] * len(bad), told(line("bank")), told(line("bank"))]


counted = standing("day_totals", "In the answer of `summary`, for each account and day: `in` is all money that came into the "
                                 "account on that day, by whatever command, also commands added later, fees that `bank` "
                                 "receives included; `fees` is the fees the account paid (`fee`); `out` is all other money "
                                 "that left it. All three are 0 or more, without a minus sign, and are not netted against "
                                 "each other, so `end` is `start` + `in` - `out` - `fees`. What counts is the day on which "
                                 "the money moved (`entry_day`); what `undo` took back never moved.")


@counted.case("deposit", "withdraw", "set_fee", "summary")
def money_in_money_out_and_fees(run):
    given = run([ANN, set_fee(1000), deposit(100), withdraw(20), deposit(10), withdraw(10), summary()])
    assert given[-1] == told(line("bank", came_in=3, end=3), line("ann", came_in=110, out=30, fees=3, end=77))


@counted.case("transfer")
def both_sides_of_a_transfer(run):
    given = run([ANN, BOB, deposit(100), transfer(40), transfer(5, "bob", "ann"), summary()])
    assert given[-1] == told(line("bank"), line("ann", came_in=105, out=40, end=65),
                             line("bob", came_in=40, out=5, end=35))


@counted.case("split")
def a_split_and_its_fee(run):
    given = run([ANN, BOB, CAT, deposit(100), set_fee(1000, "transfer"), split(30, ("bob", 1), ("cat", 2)), summary()])
    assert given[-1] == told(line("bank", came_in=3, end=3), line("ann", came_in=100, out=30, fees=3, end=67),
                             line("bob", came_in=10, end=10), line("cat", came_in=20, end=20))


@counted.case("capture", "hold", "release")
def held_money_leaves_only_when_captured(run):
    given = run([ANN, deposit(9), hold(2), hold(3), release(), NEXT_DAY, capture(2), summary(1), summary(2)])
    assert given[-2:] == [told(line("bank"), line("ann", came_in=9, end=9)),
                          told(line("bank"), line("ann", 9, out=3, end=6))]


@counted.case("interest")
def interest_comes_in_and_leaves_bank(run):
    given = run([ANN, deposit(100), interest(1000), summary()])
    assert given[-1] == told(line("bank", out=10, end=-10), line("ann", came_in=110, end=110))


@counted.case("next_day", "schedule")
def a_planned_payment_counts_on_the_day_it_runs(run):
    given = run([ANN, BOB, deposit(9), set_fee(1000, "transfer"), schedule(5), NEXT_DAY, summary(1), summary(2)])
    assert given[-2:] == [told(line("bank"), line("ann", came_in=9, end=9), line("bob")),
                          told(line("bank", came_in=1, end=1), line("ann", 9, out=5, fees=1, end=3),
                               line("bob", came_in=5, end=5))]


@counted.case("undo")
def what_was_undone_never_moved(run):
    given = run([ANN, deposit(9), withdraw(4), UNDO, summary()])
    assert given[-1] == told(line("bank"), line("ann", came_in=9, end=9))


@counted.case("batch")
def money_moved_in_a_batch_counts(run):
    given = run([ANN, batch(deposit(9), NEXT_DAY, withdraw(4)), summary(1), summary(2)])
    assert given[-2:] == [told(line("bank"), line("ann", came_in=9, end=9)),
                          told(line("bank"), line("ann", 9, out=4, end=5))]


for other in ("open", "rename", "freeze", "unfreeze", "set_limit", "set_minimum", "set_daily_limit", "set_owner", "close",
              "cancel_payment"):
    counted.exempt_command(other, "it moves no money")
for other in ("balance", "history", "audit", "accounts", "total", "holds", "available", "payments"):
    counted.exempt_command(other, "it only reads")
