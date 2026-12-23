from kit import standing, statement

NEXT = {"do": "next_day"}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


def summary(day, **more):
    return {"do": "summary", "day": day, **more}


def row(account, start=0, came=0, out=0, fees=0, end=0):
    return {"account": account, "start": start, "in": came, "out": out, "fees": fees, "end": end}


def rows(*each):
    return {"ok": True, "accounts": list(each)}


TWO = [on("open"), on("open", "bob")]

shown = statement(
    "summary",
    '`{"do": "summary", "day": d}` answers with `accounts`, a list with one object for each account that exists now and '
    "is not closed, `bank` included and frozen ones too, in the order of `account-lists-sorted`. An account that had "
    "nothing on day d, also one opened after it, is listed too; a closed account is left out, also for a day before it "
    "was closed. Each object has exactly `account` (the name now), `start`, `in`, `out`, `fees` and `end`, such as "
    '`{"account": "ann", "start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}`, all in cents. What the last five '
    "hold is said in `summary-counts-every-change`. It only reads: it is not in the audit, `undo` passes over it, it "
    "needs no permission, and `first` works for it (see `first-entries`).",
)


@shown.case()
def gives_one_object_for_each_account(run):
    commands = [on("open", "cat"), on("open"), on("deposit", amount=100), NEXT, on("deposit", amount=50)]
    commands += [on("withdraw", amount=30), on("freeze"), NEXT, on("open", "dan"), summary(2), summary(1), summary(3)]
    assert run(commands)[-3:] == [
        rows(row("bank"), row("ann", start=100, came=50, out=30, end=120), row("cat"), row("dan")),
        rows(row("bank"), row("ann", came=100, end=100), row("cat"), row("dan")),
        rows(row("bank"), row("ann", start=120, end=120), row("cat"), row("dan")),
    ]


days = statement(
    "summary-day",
    "The `day` of `summary` is a JSON integer from 1 up to today (see `next-day`), today included. Anything else (0, a "
    "negative number, a later day, a number written with a fraction such as 1.0, `true`, `null`, text, a list, an "
    "object) is refused with `bad_day` (its place is in `error-order`).",
)


@days.case()
def only_days_up_to_today(run):
    bad = [0, -1, 3, 10**30, 1.0, 1.5, True, False, None, "1", [1], {}]
    answers = run([NEXT] + [summary(day) for day in bad] + [summary(1), summary(2)])
    assert answers[1:-2] == [refused("bad_day")] * len(bad)
    assert answers[-2:] == [rows(row("bank"))] * 2


counted = standing(
    "summary-counts-every-change",
    "In `summary` of day d, `start` is the balance of the account before the first history entry of that day and `end` "
    "the balance after the last one; on a day without entries both are the balance the account had then (0 before its "
    "first entry). `in` is all money that came into the account on that day, the fees that `bank` receives included. "
    "`fees` is the fees the account paid on that day (the negative entries of kind `fee`). `out` is all other money "
    "that left it. `in`, `out` and `fees` are written without a minus sign and are 0 when there is none, so `end` is "
    "`start` + `in` - `out` - `fees`. This holds for every change of a balance, whatever command causes it, also "
    "commands added later; money on hold has not left. Design: `day_summary` in `summary.py` reads all of it from the "
    "history, and `Bank._taken_today` takes the `out` of today from it, for the daily limit.",
)


@counted.case("deposit", "withdraw", "transfer", "set_fee", "next_day", "summary")
def fees_stand_apart_and_the_bank_receives_them_as_in(run):
    commands = TWO + [on("deposit", amount=100), NEXT, fee("withdraw", 1000), fee("transfer", 2000)]
    commands += [on("deposit", amount=50), on("withdraw", amount=30), move(20), summary(2)]
    assert run(commands)[-1] == rows(
        row("bank", came=7, end=7),
        row("ann", start=100, came=50, out=50, fees=7, end=93),
        row("bob", came=20, end=20),
    )


@counted.case("split", "interest")
def splits_and_interest_count(run):
    split = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 40}
    commands = TWO + [on("deposit", amount=100), split, {"do": "interest", "rate": 1000}, summary(1)]
    assert run(commands)[-1] == rows(
        row("bank", out=10, end=-10),
        row("ann", came=106, out=40, end=66),
        row("bob", came=44, end=44),
    )


@counted.case("hold", "capture", "release", "schedule", "next_day")
def held_and_planned_money_counts_when_it_moves(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2}
    commands = TWO + [on("deposit", amount=100), on("hold", amount=30), on("hold", amount=20), plan, summary(1), NEXT]
    commands += [{"do": "capture", "hold": 1}, {"do": "release", "hold": 2}, summary(2)]
    answers = run(commands)
    assert answers[6] == rows(row("bank"), row("ann", came=100, end=100), row("bob"))
    assert answers[-1] == rows(row("bank"), row("ann", start=100, out=35, end=65), row("bob", came=5, end=5))


@counted.case("batch", "undo")
def a_batch_counts_and_what_is_undone_does_not(run):
    batch = {"do": "batch", "commands": [on("deposit", amount=9), on("withdraw", amount=4)]}
    commands = [on("open"), batch, summary(1), {"do": "undo"}, summary(1)]
    answers = run(commands)
    assert answers[2] == rows(row("bank"), row("ann", came=9, out=4, end=5))
    assert answers[4] == rows(row("bank"), row("ann"))


for command in ("balance", "history", "audit", "accounts", "total", "holds", "available", "payments"):
    counted.exempt_command(command, "it only reads")
for command in ("open", "rename", "set_owner", "freeze", "unfreeze", "set_limit", "set_minimum", "set_daily_limit",
                "close", "cancel_payment"):
    counted.exempt_command(command, "it changes no balance")
