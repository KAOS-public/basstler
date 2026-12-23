"""Days, and how much money may leave an account in one of them."""

from kit import standing, statement

from helpers import ANN, BOB, CAT, NEXT_DAY, daily_limit, deposit, history, refused, set_fee, split, split_done
from helpers import (ANN, BOB, NEXT_DAY, OK, UNDO, accounts, audit, available, balance, batch, capture, close, daily_limit,
                     deposit, done, entry, freeze, history, hold, holds, interest, paid, refused, release, set_fee, set_limit,
                     transfer, unfreeze, withdraw, TOTAL)

OVER = refused("over_daily_limit")


def day(number):
    return {"ok": True, "day": number, "failed": []}


passing = statement("next_day", 'The program knows days, numbered 1, 2, 3, ...; a newly started program is on day 1. '
                                '`{"do": "next_day"}` goes to the next day, runs the payments planned for it '
                                '(`planned_payments_run`) and answers `{"ok": true, "day": its number, "failed": [...]}`; `failed` is always '
                                'there, also when empty. '
                                "Only this command changes the day (and `undo`, which can take it back).")


@passing.case()
def days_are_counted_from_one(run):
    assert run([NEXT_DAY, NEXT_DAY]) == [day(2), day(3)]


setting = statement("set_daily_limit", '`{"do": "set_daily_limit", "account": name, "amount": n}` sets how much money may '
                                       "leave the account in one day (`daily_limit`), on every day until it is set again, "
                                       'and answers `{"ok": true, "before": as `before` says}`. `amount` is a JSON integer '
                                       "(5.0 and `true` are not) of at least 0, or `null` for no limit, otherwise "
                                       "`bad_amount`. At the start no account has a limit (`null`). It only looks up the "
                                       "account. For `bank` it is refused with `reserved`. It is accepted also when more "
                                       "than the new limit has already left today, and on a frozen account. It changes no "
                                       "balance and is no entry of a history.")


@setting.case()
def bank_gets_no_daily_limit(run):
    given = run([daily_limit(1, "bank"), daily_limit(None, "bank"), withdraw(5, "bank")])
    assert given == [refused("reserved"), refused("reserved"), {"ok": True, "balance": -5, "left": None}]


@setting.case()
def each_account_has_its_own_and_null_removes_it(run):
    given = run([ANN, BOB, deposit(9), deposit(9, "bob"), daily_limit(0), withdraw(1, "bob"), withdraw(1),
                 daily_limit(None), withdraw(9)])
    assert given[-4:] == [{"ok": True, "balance": 8, "left": 8}, OVER, {"ok": True, "before": 0},
                          {"ok": True, "balance": 0, "left": 0}]


limited = standing("daily_limit", "All money that leaves an account on one day counts against its daily limit "
                                  "(`set_daily_limit`), by whatever command, also commands added later, and also money that "
                                  "left before the limit was set. Fees do not count. Money coming in does not make up for "
                                  "it. A command that would make the sum of this day more than the limit is refused with "
                                  "`over_daily_limit` and changes nothing; exactly the limit is accepted. Each new day the "
                                  "sum starts at 0. Money that only is set aside (`hold`) has not left: it counts on the "
                                  "day it is taken (`capture`), and a capture over the limit leaves the hold. What `undo` "
                                  "took back never left. The limit changes neither `left` nor `available`. A planned payment counts on the day it "
                                  "runs; over the limit it is dropped and listed in `failed` of `next_day`, which is accepted.")


@limited.case("withdraw", "transfer", "set_daily_limit")
def withdrawals_and_transfers_add_up_to_the_limit(run):
    given = run([ANN, BOB, deposit(20), daily_limit(10), withdraw(4), transfer(7), transfer(6), withdraw(1)])
    assert given[5:] == [OVER, {"ok": True, "left": 10}, OVER]


@limited.case("withdraw", "transfer", "set_daily_limit", "next_day")
def money_that_left_before_the_limit_counts_until_the_next_day(run):
    given = run([ANN, BOB, deposit(20), withdraw(4), transfer(2), daily_limit(3), withdraw(1), NEXT_DAY, withdraw(4),
                 withdraw(3)])
    assert given[6] == OVER
    assert given[-2:] == [OVER, {"ok": True, "balance": 11, "left": 11}]


@limited.case("deposit", "transfer", "withdraw")
def money_coming_in_does_not_make_up(run):
    given = run([ANN, BOB, deposit(9, "bob"), daily_limit(5), deposit(5), withdraw(5), transfer(5, "bob", "ann"), withdraw(1)])
    assert given[-1] == OVER


@limited.case("set_fee", "withdraw", "transfer")
def fees_do_not_count(run):
    given = run([ANN, BOB, deposit(100), set_fee(1000), set_fee(1000, "transfer"), daily_limit(20), withdraw(10),
                 transfer(10), withdraw(1)])
    assert given[-3:] == [{"ok": True, "balance": 89, "left": 89}, {"ok": True, "left": 78}, OVER]


@limited.case("hold", "capture", "release", "available", "next_day")
def held_money_counts_when_it_is_captured(run):
    given = run([ANN, deposit(20), daily_limit(5), hold(4), hold(3), hold(9), release(3), available(), capture(), capture(2),
                 NEXT_DAY, capture(2)])
    assert given[3:6] == [{"ok": True, "hold": number} for number in (1, 2, 3)]
    assert given[7:10] == [{"ok": True, "available": 13}, {"ok": True, "left": 13}, OVER]
    assert given[-1] == {"ok": True, "left": 13}


@limited.case("undo", "withdraw")
def what_was_undone_never_left(run):
    given = run([ANN, deposit(20), daily_limit(5), withdraw(5), UNDO, withdraw(5)])
    assert given[-1] == {"ok": True, "balance": 15, "left": 15}


@limited.case("batch", "withdraw")
def money_leaving_in_a_batch_counts(run):
    given = run([ANN, deposit(20), daily_limit(5), batch(withdraw(3), withdraw(3)), batch(withdraw(3)), withdraw(3)])
    assert given[3] == {"ok": False, "error": "over_daily_limit", "at": 1}
    assert given[-1] == OVER


@limited.case("interest", "set_daily_limit")
def interest_is_paid_by_bank_which_has_no_daily_limit(run):
    assert run([ANN, deposit(100), daily_limit(0), interest(100)])[-1] == paid(1)


for other in ("open", "close"):
    limited.exempt_command(other, "it takes no money out of an account")
for other in ("balance", "history", "audit", "accounts", "total", "holds"):
    limited.exempt_command(other, "it only reads")
for other in ("freeze", "unfreeze", "set_limit"):
    limited.exempt_command(other, "it takes no money out of an account")


dated = standing("entry_day", "Each entry of a history has the field `day`: the number of the day (`next_day`) on which it "
                              "was written, also the entries of fees. It stays as it is on later days.")


@dated.case("next_day", "deposit", "withdraw", "transfer", "set_fee", "history")
def entries_keep_the_day_they_were_written(run):
    given = run([ANN, BOB, deposit(100), NEXT_DAY, set_fee(1000), withdraw(10), NEXT_DAY, transfer(5), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 100, 100), entry(2, "withdraw", -10, 90, day=2),
                                    entry(3, "fee", -1, 89, day=2), entry(5, "transfer", -5, 84, day=3)]


@dated.case("capture", "interest", "batch")
def also_entries_of_capture_interest_and_batches(run):
    given = run([ANN, batch(deposit(200), NEXT_DAY, hold(100), capture()), NEXT_DAY, interest(100), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 200, 200), entry(2, "capture", -100, 100, day=2),
                                    entry(4, "interest", 1, 101, day=3)]


@dated.case("undo")
def undo_goes_back_to_the_earlier_day(run):
    given = run([ANN, NEXT_DAY, UNDO, deposit(1), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 1, 1)]


for other in ("open", "balance", "freeze", "unfreeze", "set_limit", "set_daily_limit", "audit", "accounts", "total", "close",
              "hold", "release", "holds", "available"):
    dated.exempt_command(other, "it writes no entry and answers with none")


for other in ("schedule", "cancel_payment", "payments"):
    limited.exempt_command(other, "it takes no money out of an account; a payment counts when `next_day` runs it")
    dated.exempt_command(other, "it writes no entry and answers with none")


limited.exempt_command("rename", "it takes no money out of an account; what has left goes with a renamed account (`renamed_is_the_same_account`)")
dated.exempt_command("rename", "it writes no entry and answers with none")

limited.exempt_command("set_owner", "it moves no money")

dated.exempt_command("set_owner", "it moves no money")


limited.exempt_command("set_minimum", "it moves no money")


dated.exempt_command("set_minimum", "it moves no money")


@limited.case("split", "set_daily_limit")
def a_split_counts_its_whole_amount_once_but_not_its_fee(run):
    given = run([ANN, BOB, CAT, deposit(30), set_fee(1000, "transfer"), daily_limit(10),
                 split(10, ("bob", 1), ("cat", 1)), split(1, ("bob", 1))])
    assert given[-2:] == [split_done([5, 5], 19), refused("over_daily_limit")]


@dated.case("split", "next_day")
def a_split_is_dated(run):
    given = run([ANN, BOB, deposit(1), NEXT_DAY, split(1, ("bob", 1)), history("bob")])
    assert given[-1]["entries"][-1]["day"] == 2


from helpers import summary


limited.exempt_command("summary", "it only reads")


dated.exempt_command("summary", "it writes no entry and answers with none")
