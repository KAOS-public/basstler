from kit import statement

DONE = {"ok": True}
NEXT = {"do": "next_day"}
PAYMENTS = {"do": "payments"}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


def planned(number, amount, source="ann", target="bob", day=2):
    return {"payment": number, "from": source, "to": target, "amount": amount, "day": day}


def listed(*payments):
    return {"ok": True, "payments": list(payments)}


def ran(day, *failed):
    return {"ok": True, "day": day, "failed": [{"payment": number, "error": error} for number, error in failed]}


RICH = [on("open"), on("open", "bob"), on("deposit", amount=100)]

scheduling = statement(
    "schedule",
    '`{"do": "schedule", "from": name, "to": name, "amount": n, "day": d}` plans a transfer of n cents for day d and '
    "answers with `payment`, its number, and no other fields: 1, 2, 3, ... over all accounts; only accepted plans use "
    "up a number, and a number is never used again, unless `undo` takes back the `schedule` that got it. `amount` is as "
    "in `amounts`. `day` must be a JSON integer later than today (see `next-day`), of any size; anything else (today, "
    "an earlier day, a number written with a fraction or exponent, `true`, `null`, text, a list, an object) is refused "
    "with `bad_day`. Both accounts are looked up as for `transfer` (`unknown_account`, `same_account`, `closed`). "
    "Whether they are frozen, have enough money or are within the daily limit does not matter yet. Planning changes no "
    "balance, writes no entry and sets no money aside.",
)


@scheduling.case()
def payments_are_numbered_and_may_exceed_the_money(run):
    commands = RICH + [plan(500), plan(1, day=1), plan(10**30, "bob", "ann", day=10**30), on("available"), {"do": "total"}]
    commands += [on("history")]
    answers = run(commands)
    assert answers[3:8] == [
        {"ok": True, "payment": 1},
        refused("bad_day"),
        {"ok": True, "payment": 2},
        {"ok": True, "available": 100},
        {"ok": True, "total": 100},
    ]
    assert len(answers[8]["entries"]) == 1


@scheduling.case()
def the_day_is_a_later_whole_number(run):
    bad = [0, -1, 1, 2, 3.0, 2.5, True, None, "3", [3], {}]
    commands = RICH + [NEXT] + [plan(1, day=d) for d in bad] + [plan(1, day=3)]
    assert run(commands)[4:] == [refused("bad_day")] * len(bad) + [{"ok": True, "payment": 1}]


cancelling = statement(
    "cancel-payment",
    '`{"do": "cancel_payment", "payment": number}` cancels the planned payment and answers `{"ok": true}` with no '
    "further fields. `payment` must be the JSON integer of a payment still to come; anything else (a number never given "
    "out, a payment that was cancelled, one whose day has come, whether it was carried out or refused, one ended by "
    "`close`, `true`, 1.0, text, `null`, a list, an object) is refused with `unknown_payment` (its place is in "
    "`error-order`). Frozen accounts do not prevent it.",
)


@cancelling.case()
def only_a_payment_still_to_come_is_cancelled(run):
    bad = [0, 3, -1, True, 1.0, "1", None, [1], {}]
    commands = RICH + [plan(1), plan(500)] + [cancel(n) for n in bad] + [NEXT, cancel(1), cancel(2)]
    commands += [plan(1, day=3), cancel(3), cancel(3), NEXT, on("balance")]
    answers = run(commands)
    gone = refused("unknown_payment")
    assert answers[5:5 + len(bad)] == [gone] * len(bad)
    assert answers[-7:] == [gone, gone, {"ok": True, "payment": 3}, DONE, gone, ran(3), {"ok": True, "balance": 99}]


listing = statement(
    "payments",
    '`{"do": "payments"}` answers with `payments`, the list of the payments still to come of all accounts, each an '
    'object with exactly `payment` (its number), `from`, `to`, `amount` and `day`, such as `{"payment": 1, "from": '
    '"ann", "to": "bob", "amount": 100, "day": 3}`, highest number first (see `highest-number-first`), whatever their '
    "days. A payment that was cancelled, ended by `close` or whose day has come is not in it. It needs no account, only "
    "reads, and `first` works for it (see `first-entries`).",
)


@listing.case()
def lists_what_is_still_to_come(run):
    commands = RICH + [PAYMENTS, plan(1, day=3), plan(2), plan(3, "bob", "ann", day=4), PAYMENTS, NEXT, cancel(3), PAYMENTS]
    answers = run(commands)
    assert answers[3] == listed()
    assert answers[7] == listed(planned(3, 3, "bob", "ann", day=4), planned(2, 2), planned(1, 1, day=3))
    assert answers[-1] == listed(planned(1, 1, day=3))


running = statement(
    "planned-payments-run",
    "`next_day` carries out the payments of the new day in the order of their numbers, lowest first, each exactly as if "
    "the command `transfer` with its `from`, `to` and `amount` was given on the new day by the owner of `from`, so that it "
    "needs no permission then (see `owner-permission`): the same other checks, the fee of "
    "`transfer` at its present rate, entries of kind `transfer` (and `fee`) with the new day, and the daily limit of "
    "the new day. So each sees what those before it did. A payment that is refused changes nothing and is dropped: it "
    "is not tried again, and `next_day` is still accepted. The answer of `next_day` always has `failed`, a list with "
    '`{"payment": number, "error": code}` for each refused one, in the order in which they were tried, empty when there '
    "is none. It has no `left`. `audit` lists only the `next_day`, not the transfers, and one `undo` takes back the day "
    "with all of them, so that they are still to come.",
)


@running.case()
def due_payments_are_tried_in_the_order_of_their_numbers(run):
    commands = RICH + [plan(150, day=3), plan(60, day=3), plan(50, day=3), plan(40, day=3), plan(100, "bob", "ann", day=3)]
    commands += [NEXT, on("balance"), NEXT, on("balance"), on("balance", "bob"), NEXT]
    assert run(commands)[8:] == [
        ran(2),
        {"ok": True, "balance": 100},
        ran(3, (1, "insufficient"), (3, "insufficient")),
        {"ok": True, "balance": 100},
        {"ok": True, "balance": 0},
        ran(4),
    ]


@running.case()
def each_is_a_transfer_of_the_new_day(run):
    fee = {"do": "set_fee", "kind": "transfer", "rate": 1000}
    commands = RICH + [plan(10), fee, NEXT, on("history"), {"do": "audit"}, {"do": "undo"}, PAYMENTS, on("balance")]
    answers = run(commands)
    assert answers[6]["entries"][1:] == [
        {"number": 2, "kind": "transfer", "amount": -10, "balance": 90, "day": 2},
        {"number": 4, "kind": "fee", "amount": -1, "balance": 89, "day": 2},
    ]
    assert answers[7]["commands"][-2:] == ["set_fee", "next_day"]
    assert answers[-2:] == [listed(planned(1, 10)), {"ok": True, "balance": 100}]
