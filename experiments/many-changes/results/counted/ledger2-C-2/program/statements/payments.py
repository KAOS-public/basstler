from kit import statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
NEXT = {"do": "next_day"}
LIST = {"do": "payments"}
CANCEL = {"do": "cancel_payment", "payment": 1}
DONE = {"ok": True}
UNKNOWN = {"ok": False, "error": "unknown_payment"}


def plan(day=2, source="ann", target="bob", amount=100):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def listed(number, day=2, source="ann", target="bob", amount=100):
    return {"payment": number, "from": source, "to": target, "amount": amount, "day": day}


scheduling = statement(
    "schedule",
    "`schedule` plans a transfer of `amount` (see `amounts`) from the account `from` to the account `to` on the day "
    "`day` and answers `payment`, the number of this planned payment: 1, 2, 3, ... over all accounts together; a "
    "refused `schedule` uses up no number and the number of an ended payment is not used again (only a `schedule` "
    "taken back by `undo` frees its number). `day` must be a JSON whole number, written without fraction or exponent, "
    "greater than the number of the present day (see `days`), otherwise `bad_day`; there is no upper limit. Both "
    "accounts must exist (`unknown_account`), differ (`same_account`) and not be closed (`closed`). Whether they are "
    "frozen, the money, limits, holds, daily limits and fees do not matter yet. It changes no balance and sets no "
    "money aside.",
)


@scheduling.case()
def payments_are_numbered_and_refused_ones_use_no_number(run):
    got = run([OPEN, BOB, plan(), plan(day=1), plan(target="ann"), plan(target="eve"), plan(day=10**20),
               CANCEL, plan(), {"do": "balance", "account": "ann"}])
    assert got[2] == {"ok": True, "payment": 1}
    assert [a.get("error") for a in got[3:6]] == ["bad_day", "same_account", "unknown_account"]
    assert got[6:] == [{"ok": True, "payment": 2}, DONE, {"ok": True, "payment": 3}, {"ok": True, "balance": 0}]


@scheduling.case()
def the_day_must_be_a_whole_number_after_today(run):
    bad = [-1, 0, 1, 2, 3.0, 3.5, True, "3", None, [3]]
    got = run([OPEN, BOB, NEXT, *(plan(day=day) for day in bad), plan(day=3)])
    assert got[3:-1] == [{"ok": False, "error": "bad_day"}] * len(bad)
    assert got[-1] == {"ok": True, "payment": 1}


cancelling = statement(
    "cancel_payment",
    "`cancel_payment` ends the planned payment whose number is `payment`, so that it is never carried out; it answers "
    "no field of its own, also while an account of the payment is frozen. It is refused with `unknown_payment` when "
    "`payment` is not the number of a payment still to come: never given, cancelled, its day has come (whether it was "
    "carried out or refused) or ended by `close` (see `closing_ends_plans`). Any value that is not a JSON whole number "
    "written without fraction or exponent is no number of a payment.",
)


@cancelling.case()
def only_payments_still_to_come_can_be_cancelled(run):
    bad = [0, 3, True, 1.0, "1", None, [1], {}]
    got = run([OPEN, BOB, plan(), plan(), *({**CANCEL, "payment": value} for value in bad),
               {"do": "freeze", "account": "ann"}, CANCEL, CANCEL, NEXT, {**CANCEL, "payment": 2}])
    assert got[4:4 + len(bad)] == [UNKNOWN] * len(bad)
    assert got[-4:-2] == [DONE, UNKNOWN]
    assert got[-2]["failed"] == [{"payment": 2, "error": "frozen"}]
    assert got[-1] == UNKNOWN


listing = statement(
    "payments",
    "`payments` answers `payments`, the list of the payments still to come, of all accounts together, each with "
    "exactly the fields `payment`, its number, `from`, `to`, `amount` and `day`; the highest number first (see "
    "`highest_number_first`), whatever their days. It only reads (for `first` see `first_entries`).",
)


@listing.case()
def those_still_to_come_highest_number_first(run):
    got = run([OPEN, BOB, plan(day=5), plan(), plan(day=3, source="bob", target="ann", amount=7), plan(day=9),
               {**CANCEL, "payment": 4}, NEXT, LIST])
    assert got[-1] == {"ok": True, "payments": [listed(3, 3, "bob", "ann", 7), listed(1, 5)]}


running = statement(
    "planned_payments_run",
    "`next_day` goes to the new day and then carries out the planned payments of that day one after the other in the "
    "order of their numbers, lowest first, each exactly as the command `transfer` with its `from`, `to` and `amount` "
    "does when given on the new day: with the same checks, fee (at the rate then), entries (kind `transfer`, the new "
    "day) and counting for the daily limit, each seeing what those before it did. A refused payment changes nothing "
    "and is dropped: it is not tried again. `next_day` itself is still accepted and answers, besides `day`, always "
    "`failed`: the list of the refused payments, each with exactly `payment`, its number, and `error`, the code, in "
    "the order in which they were tried; empty when there are none. The payments are part of `next_day`, not commands "
    "of their own: `audit` lists only `next_day` and one `undo` takes back the day and all of them.",
)


@running.case()
def payments_run_on_their_day_in_number_order(run):
    got = run([OPEN, BOB, DEPOSIT, plan(day=3), plan(amount=400), plan(source="bob", target="ann", amount=350),
               plan(amount=451), NEXT, {"do": "history", "account": "bob"}, NEXT, NEXT])
    assert got[7] == {"ok": True, "day": 2, "failed": [{"payment": 4, "error": "insufficient"}]}
    assert [(e["kind"], e["amount"], e["day"]) for e in got[8]["entries"]] == [
        ("transfer", 400, 2), ("transfer", -350, 2)]
    assert got[9] == {"ok": True, "day": 3, "failed": []}
    assert got[10] == {"ok": True, "day": 4, "failed": []}


@running.case()
def the_fee_and_limit_of_the_new_day_count_and_refused_ones_are_dropped(run):
    fee = {"do": "set_fee", "kind": "transfer", "rate": 1000}
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 100}
    got = run([OPEN, BOB, DEPOSIT, {"do": "withdraw", "account": "ann", "amount": 100}, limit, plan(), plan(amount=1),
               fee, NEXT, {"do": "balance", "account": "ann"}, {**limit, "amount": None}, NEXT, LIST])
    assert got[8]["failed"] == [{"payment": 2, "error": "over_daily_limit"}]
    assert got[9] == {"ok": True, "balance": 290}
    assert got[11]["failed"] == []
    assert got[12] == {"ok": True, "payments": []}
