from kit import standing, statement

DONE = {"ok": True}
UNDO = {"do": "undo"}
NEXT = {"do": "next_day"}


def refused(code, **more):
    return {"ok": False, "error": code, **more}


OVER = refused("over_daily_limit")


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def daily(amount, account="ann"):
    return on("set_daily_limit", account, amount=amount)


def take(amount, account="ann"):
    return on("withdraw", account, amount=amount)


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def capture(number):
    return {"do": "capture", "hold": number}


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


def day(number):
    return {"ok": True, "day": number, "failed": []}


def was(value):
    return {"ok": True, "before": value}


RICH = [on("open"), on("open", "bob"), on("deposit", amount=1000)]

days = statement(
    "next-day",
    'The program knows days, numbered 1, 2, 3, ...; it starts on day 1. `{"do": "next_day"}` goes to the next day and '
    "answers with `day`, its number, and `failed` (see `planned-payments-run`), and no other fields. Nothing else makes a day pass (not the clock). It needs no "
    "account and other fields are ignored. It does not only read: `audit` lists it and `undo` takes it back, which "
    "returns to the day before. Each history entry has the `day` it was written on.",
)


@days.case()
def days_count_up_from_one(run):
    commands = [on("open"), on("deposit", amount=1), NEXT, NEXT, on("deposit", amount=1), UNDO, UNDO, NEXT]
    commands += [on("deposit", amount=1), on("history")]
    answers = run(commands)
    assert [answers[i] for i in (2, 3, 7)] == [day(2), day(3), day(3)]
    assert [entry["day"] for entry in answers[-1]["entries"]] == [1, 3]


setting = statement(
    "set-daily-limit",
    '`{"do": "set_daily_limit", "account": name, "amount": n}` sets how much money may leave the account in one day (see '
    "`daily-limit`). `amount` is a JSON integer of at least 0, of any size, or `null` for no limit; anything else is "
    "refused with `bad_amount`. It answers with `before`, the daily limit until then (`null` when there was none), and "
    "no other fields. A new account has no daily limit. The limit holds on every day until it is set again. It may be "
    "set below what has already left today, and also while the account is frozen. Names are looked up as in `lookups`. "
    "For `bank` it is refused with `reserved`, so `bank` never has a daily limit.",
)


@setting.case()
def takes_a_whole_number_or_null(run):
    bad = [-1, 1.5, 5.0, True, False, "5", [5], {}]
    commands = [on("open")] + [daily(n) for n in bad] + [daily(0), daily(10**30), daily(None), daily(None)]
    assert run(commands)[1:] == [refused("bad_amount")] * len(bad) + [was(None), was(0), was(10**30), was(None)]


@setting.case()
def is_refused_for_the_bank(run):
    commands = [daily(5, "bank"), daily(None, "bank"), daily(-1, "bank"), daily(1, "Bank")]
    assert run(commands) == [refused("reserved")] * 2 + [refused("bad_amount"), refused("unknown_account")]


@setting.case()
def null_ends_the_limit(run):
    commands = RICH + [daily(0), take(1), daily(None), take(1)]
    assert run(commands)[4:] == [OVER, was(0), {"ok": True, "balance": 999, "left": 999}]


limited = standing(
    "daily-limit",
    "The daily limit of an account (see `set-daily-limit`) bounds all money that leaves it on one day, by whatever "
    "command, also commands added later, and also money that left before the limit was set that day. Fees do not count. "
    "Money coming in does not give any of it back, and money put on hold has not left (a `capture` counts on the day of "
    "the capture). A command that would make the sum of the day larger than the limit is refused with "
    "`over_daily_limit` (its place is in `error-order`); exactly the limit is accepted. The limit does not change what "
    "`left` and `available` answer. Design: `Bank._taken_today` reads the sum from the history, and "
    "`Bank._require_within_daily_limit` tests it for `Bank._take_out`.",
)


@limited.case("withdraw", "transfer", "set_daily_limit", "next_day")
def all_money_out_counts_until_the_next_day(run):
    commands = RICH + [take(30), daily(100), move(71), move(70), take(1), on("deposit", amount=50), take(1), NEXT]
    commands += [take(101), take(100), move(1)]
    answers = run(commands)[5:]
    assert [answer.get("error") for answer in answers] == [
        "over_daily_limit", None, "over_daily_limit", None, "over_daily_limit", None, "over_daily_limit", None,
        "over_daily_limit",
    ]


@limited.case("withdraw", "transfer")
def fees_do_not_count(run):
    fees = [{"do": "set_fee", "kind": kind, "rate": 1000} for kind in ("withdraw", "transfer")]
    commands = RICH + fees + [daily(100), take(50), move(50), take(1)]
    assert [answer["ok"] for answer in run(commands)[-3:]] == [True, True, False]


@limited.case("hold", "capture", "release", "available")
def holds_count_only_when_captured(run):
    commands = RICH + [daily(50), on("hold", amount=60), on("hold", amount=50), on("available"), capture(1)]
    commands += [on("holds"), capture(2), take(1), {"do": "release", "hold": 1}, NEXT, take(50)]
    answers = run(commands)
    assert answers[6:8] == [{"ok": True, "available": 890}, OVER]
    assert answers[8]["holds"] == [{"hold": 2, "amount": 50}, {"hold": 1, "amount": 60}]
    assert answers[9:12] == [{"ok": True, "left": 890}, OVER, DONE]
    assert answers[-1] == {"ok": True, "balance": 900, "left": 900}


@limited.case("undo")
def what_is_undone_no_longer_counts(run):
    commands = RICH + [daily(10), take(10), UNDO, take(10), NEXT, UNDO, take(1)]
    answers = run(commands)
    assert answers[6]["ok"]
    assert answers[-1] == OVER


@limited.case("batch")
def a_batch_counts_all_its_commands(run):
    commands = RICH + [daily(10), batch(take(6), take(5)), take(10)]
    answers = run(commands)
    assert answers[4] == refused("over_daily_limit", at=1)
    assert answers[5]["ok"]


@limited.case("interest")
def the_bank_pays_interest_without_a_limit(run):
    commands = RICH + [daily(0), {"do": "interest", "rate": 10000}]
    assert run(commands)[-1] == {"ok": True, "paid": 1000, "left": None}


for command in ("open", "deposit"):
    limited.exempt_command(command, "no money leaves an account that has a daily limit")
for command in ("balance", "history", "holds", "audit", "accounts", "total"):
    limited.exempt_command(command, "it only reads")
for command in ("freeze", "unfreeze", "set_limit", "set_fee", "close"):
    limited.exempt_command(command, "it takes no money out of an account")


def plan(amount, day=2):
    return {"do": "schedule", "from": "ann", "to": "bob", "amount": amount, "day": day}


@limited.case("schedule", "next_day")
def a_planned_payment_counts_on_its_day(run):
    commands = RICH + [daily(10), take(10), plan(11), plan(6), plan(5), plan(4), NEXT, take(1)]
    answers = run(commands)
    assert [answer["ok"] for answer in answers[5:9]] == [True] * 4
    over = [{"payment": number, "error": "over_daily_limit"} for number in (1, 3)]
    assert answers[9:] == [{"ok": True, "day": 2, "failed": over}, OVER]


for command in ("cancel_payment", "payments"):
    limited.exempt_command(command, "it takes no money out of an account")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@limited.case("rename", "withdraw")
def renaming_gives_nothing_of_the_day_back(run):
    commands = RICH + [daily(10), take(6), rename(), take(5, "anna"), take(4, "anna")]
    assert [answer.get("error") for answer in run(commands)[-2:]] == ["over_daily_limit", None]


limited.exempt_command("set_owner", "it takes no money out")


limited.exempt_command("set_minimum", "it takes no money out")


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@limited.case("split", "set_daily_limit")
def the_whole_split_amount_counts_for_the_day(run):
    commands = RICH + [on("open", "bob"), on("open", "cat"), daily(10), split(11, ("bob", 1), ("cat", 1))]
    commands += [split(10, ("bob", 1), ("cat", 1)), take(1)]
    assert [answer.get("error") for answer in run(commands)[-3:]] == ["over_daily_limit", None, "over_daily_limit"]


limited.exempt_command("summary", "it only reads")
