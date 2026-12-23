"""Planned payments."""

from kit import statement

from helpers import (ANN, BOB, NEXT_DAY, OK, UNDO, audit, balance, batch, cancel, daily_limit, deposit, done, entry, failure,
                     freeze, history, new_day, payments, planned_as, refused, schedule, scheduled, set_fee, unfreeze)

CAT = {"do": "open", "account": "cat"}


def waiting(*planned):
    return {"ok": True, "payments": list(planned)}


planning = statement("schedule", '`{"do": "schedule", "from": name, "to": name, "amount": n, "day": d}` plans a transfer of n '
                                 'cents for day d and answers `{"ok": true, "payment": number}`. Payments are numbered 1, 2, '
                                 "3, ... over all accounts together; only accepted ones use a number, and no number is used "
                                 "again (one taken back by `undo` was never made). Both accounts are only looked up "
                                 "(`unknown_account`), must differ (`same_account`) and must not be closed (`closed`). "
                                 "Whether they are frozen, have enough money or are within a daily limit does not matter yet, "
                                 "and nothing is set aside or moved.")


@planning.case()
def payments_are_numbered_and_move_nothing_yet(run):
    given = run([ANN, BOB, CAT, schedule(100), schedule(1, 9, "cat", "bank"), balance(), history()])
    assert given[3:] == [scheduled(1), scheduled(2), {"ok": True, "balance": 0}, {"ok": True, "entries": []}]


@planning.case()
def money_and_daily_limit_do_not_matter_yet(run):
    assert run([ANN, BOB, daily_limit(0), freeze(), schedule(100)])[-1] == scheduled(1)


wrong_day = statement("bad_day", "The `day` of `schedule` must be a JSON integer (5.0 and `true` are not) later than the "
                                 "present day (`next_day`), otherwise it is refused with `bad_day`.")


@wrong_day.case()
def only_later_days_can_be_planned(run):
    bad = [1, 0, -1, 2.0, 2.5, True, "2", None]
    given = run([ANN, BOB, *[schedule(1, d) for d in bad], NEXT_DAY, schedule(1, 2), schedule(1, 3)])
    assert given[2:-3] == [refused("bad_day")] * len(bad)
    assert given[-2:] == [refused("bad_day"), scheduled(1)]


cancelling = statement("cancel_payment", '`{"do": "cancel_payment", "payment": number}` cancels the payment, which then never '
                                         'runs, and answers `{"ok": true}`. A payment that does not exist, was cancelled, was '
                                         "ended by closing an account (`closing_ends_what_is_planned`) or whose day has come "
                                         "(whether it succeeded or failed) is refused with `unknown_payment`. Only a JSON "
                                         'integer names a payment: `true`, 1.0 or "1" name none.')


@cancelling.case()
def a_cancelled_payment_never_runs(run):
    given = run([ANN, BOB, deposit(5), schedule(5), cancel(), cancel(), NEXT_DAY, balance()])
    assert given[4:] == [OK, refused("unknown_payment"), new_day(2), {"ok": True, "balance": 5}]


@cancelling.case()
def only_waiting_payments_can_be_cancelled(run):
    bad = [0, -1, 3, 1.0, True, "1", None, [1]]
    given = run([ANN, BOB, deposit(5), schedule(5), schedule(5), *map(cancel, bad), NEXT_DAY, cancel(1), cancel(2)])
    assert given[5:-3] == [refused("unknown_payment")] * len(bad)
    assert given[-2:] == [refused("unknown_payment")] * 2


listing = statement("payments", '`{"do": "payments"}` answers `{"ok": true, "payments": [...]}`: one `{"payment": number, '
                                '"from": name, "to": name, "amount": cents, "day": d}` and nothing more for each payment still '
                                "to come (neither run, failed, cancelled nor ended by closing), of all accounts, highest "
                                "number first (`highest_number_first`). It only reads and can carry `first` (`first`).")


@listing.case()
def lists_what_is_still_to_come(run):
    given = run([ANN, BOB, schedule(1, 2), schedule(2, 3), schedule(3, 3, "bob", "ann"), cancel(3), NEXT_DAY, payments(),
                 audit()])
    assert given[-2] == waiting(planned_as(2, 2, 3))
    assert given[-1]["commands"] == ["open", "open", "schedule", "schedule", "schedule", "cancel_payment", "next_day"]


running = statement("planned_payments_run", "`next_day` runs the payments planned for the new day one after the other, lowest "
                                            "number first, each exactly as if `transfer` with its `from`, `to` and `amount` "
                                            "was given on the new day: with the checks, fee rate, daily limit and history "
                                            "entries (kind `transfer` and `fee`) of that moment, each seeing what those before "
                                            "it did; only, it needs no permission (`owner_only`), whoever owns `from` by then. "
                                            "A payment that is refused changes nothing and is dropped for good; "
                                            "`next_day` is accepted nevertheless, and its `failed` lists "
                                            '`{"payment": number, "error": "<the code transfer answers>"}` for these, in the '
                                            "order in which they were tried. The payments are part of `next_day`, not commands "
                                            "of their own: `audit` does not list them, and one `undo` takes back the day and "
                                            "all of them.")


@running.case()
def runs_on_its_day_and_not_before(run):
    given = run([ANN, BOB, deposit(9), schedule(4, 3), NEXT_DAY, balance("bob"), NEXT_DAY, balance("bob"), NEXT_DAY,
                 balance("bob")])
    assert given[4:] == [new_day(2), {"ok": True, "balance": 0}, new_day(3), {"ok": True, "balance": 4}, new_day(4),
                         {"ok": True, "balance": 4}]


@running.case()
def runs_in_the_order_of_the_numbers_and_drops_the_refused(run):
    given = run([ANN, BOB, CAT, deposit(5), schedule(6), schedule(5, 2, "bob", "cat"), schedule(5),
                 schedule(5, 2, "bob", "cat"), schedule(1), NEXT_DAY, payments(), deposit(9), NEXT_DAY, balance("cat")])
    assert given[9] == new_day(2, failure(1, "insufficient"), failure(2, "insufficient"), failure(5, "insufficient"))
    assert given[10] == waiting()
    assert given[-2:] == [new_day(3), {"ok": True, "balance": 5}]


@running.case()
def is_checked_as_the_new_day_stands(run):
    given = run([ANN, BOB, deposit(20), daily_limit(5), deposit(1), schedule(5), schedule(1), schedule(1, 3), freeze(),
                 NEXT_DAY, unfreeze(), NEXT_DAY])
    assert given[9] == new_day(2, failure(1, "frozen"), failure(2, "frozen"))
    assert given[-1] == new_day(3)


@running.case()
def the_daily_limit_starts_anew_and_counts_the_payments(run):
    given = run([ANN, BOB, deposit(20), daily_limit(5), {"do": "withdraw", "account": "ann", "amount": 5}, schedule(4),
                 schedule(2), NEXT_DAY])
    assert given[-1] == new_day(2, failure(2, "over_daily_limit"))


@running.case()
def takes_the_fee_of_that_day(run):
    given = run([ANN, BOB, deposit(20), schedule(10), set_fee(1000, "transfer"), NEXT_DAY, history()])
    assert given[-1]["entries"][1:] == [entry(2, "transfer", -10, 10, day=2), entry(4, "fee", -1, 9, day=2)]


@running.case()
def undo_and_batch_treat_the_day_as_one(run):
    given = run([ANN, BOB, deposit(5), batch(schedule(5), NEXT_DAY), UNDO, batch(schedule(5)), NEXT_DAY, UNDO, payments(),
                 balance()])
    assert given[3] == done(scheduled(1), new_day(2))
    assert given[-2:] == [waiting(planned_as(1, 5)), {"ok": True, "balance": 5}]
