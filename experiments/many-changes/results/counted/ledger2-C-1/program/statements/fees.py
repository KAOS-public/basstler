from kit import standing, statement

DONE = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def two_accounts(cents):
    """Commands that open ann and bob and put cents on ann."""
    return [on("open"), on("open", "bob"), on("deposit", amount=cents)]


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


def was(value):
    return {"ok": True, "before": value}


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": 1}


bank_account = statement(
    "bank-account",
    "There is always an account named `bank` (exactly so: `Bank` is another name). It exists from the start of the "
    "program with balance 0 and no entries, without any command, so `audit` lists nothing for it, and opening it is "
    "refused with `exists`. Apart from what `bank-has-enough-money`, `fees`, `interest`, `set-daily-limit` and `set-minimum` say, it is an account like any other: "
    "it can receive deposits and transfers, pay, and be frozen; but it cannot be closed (see `close`) or renamed (see `rename`).",
)


@bank_account.case()
def the_bank_is_there_from_the_start(run):
    commands = [{"do": "audit"}, on("balance", "bank"), on("history", "bank"), on("open", " bank "), on("open", "Bank")]
    assert run(commands) == [
        {"ok": True, "commands": []},
        {"ok": True, "balance": 0},
        {"ok": True, "entries": []},
        refused("exists"),
        DONE,
    ]


fees = statement(
    "fees",
    '`{"do": "set_fee", "kind": kind, "rate": n}` sets the fee of the command `kind`, which is `"withdraw"` or '
    '`"transfer"` (compared exactly), to n hundredths of a percent of the amount (50 is half a percent, 10000 the whole '
    "amount). It answers with `before` (see `set-answers-before`), the rate of that kind until then, and no other "
    "fields. `rate` must be a JSON integer of at least 0, of any size (also above 10000), else `bad_amount`. Any other "
    "`kind`, also one that is not text, is refused with `unknown_command`, which comes before `bad_amount`. At the "
    "start both rates are 0, and each rate is set on its own.\n"
    "Each accepted `withdraw` or `transfer` takes, besides the amount, the fee (amount times the rate of that command "
    "divided by 10000, rounded as in `rounding`) from the account the money leaves and gives it to `bank`, also when "
    "`bank` is the account a transfer reaches. The account needs enough for amount and fee together (balance plus "
    "limit, or what `minimum-is-kept` leaves), else `insufficient`. When the money leaves `bank` there is no fee. A `split` costs the fee of one `transfer` of its whole amount, at the rate of `transfer`, rounded up once (see `split`); it has no rate of its own. No other command costs a fee. The "
    "entries of the fee are as in `history-records-every-change`; a fee of 0 makes none. A fee changes the balance of "
    "`bank`, also when `bank` is frozen (see `frozen-balance`).",
)


@fees.case()
def each_kind_has_its_own_rate(run):
    commands = two_accounts(100000) + [fee("withdraw", 50), on("withdraw", amount=1000), move(1000), fee("transfer", 100)]
    commands += [move(1000), on("withdraw", amount=1000), on("balance", "bank")]
    assert run(commands)[3:] == [
        was(0),
        {"ok": True, "balance": 98995, "left": 98995},
        {"ok": True, "left": 97995},
        was(0),
        {"ok": True, "left": 96985},
        {"ok": True, "balance": 95980, "left": 95980},
        {"ok": True, "balance": 20},
    ]


@fees.case()
def the_account_needs_amount_and_fee_together(run):
    commands = two_accounts(1010) + [fee("withdraw", 100), fee("transfer", 100), on("withdraw", amount=1001), move(1001)]
    commands += [on("set_limit", limit=2), move(1001), on("balance", "bank")]
    assert run(commands)[5:] == [
        refused("insufficient"),
        refused("insufficient"),
        was(0),
        {"ok": True, "left": 0},
        {"ok": True, "balance": 11},
    ]


@fees.case()
def the_fee_is_recorded_after_the_command(run):
    commands = two_accounts(1000) + [fee("transfer", 1000), move(100), on("history"), on("history", "bob"), on("history", "bank")]
    commands += [move(10, target="bank"), on("history", "bank")]
    answers = run(commands)
    assert [answers[i]["entries"] for i in (5, 6, 7)] == [
        [entry(1, "deposit", 1000, 1000), entry(2, "transfer", -100, 900), entry(4, "fee", -10, 890)],
        [entry(3, "transfer", 100, 100)],
        [entry(5, "fee", 10, 10)],
    ]
    assert answers[-1]["entries"][1:] == [entry(7, "transfer", 10, 20), entry(9, "fee", 1, 21)]


@fees.case()
def money_leaving_the_bank_costs_nothing(run):
    commands = [on("open"), fee("withdraw", 10000), fee("transfer", 10000), on("withdraw", "bank", amount=5)]
    commands += [move(7, source="bank", target="ann"), on("history", "bank"), on("balance")]
    assert run(commands)[-2:] == [
        {"ok": True, "entries": [entry(1, "withdraw", -5, -5), entry(2, "transfer", -7, -12)]},
        {"ok": True, "balance": 7},
    ]


@fees.case()
def a_frozen_bank_gets_the_fee(run):
    commands = two_accounts(1000) + [on("freeze", "bank"), on("withdraw", amount=1), fee("withdraw", 1), fee("transfer", 1)]
    commands += [on("withdraw", amount=1), move(1), on("balance")]
    answers = run(commands)
    assert answers[4] == {"ok": True, "balance": 999, "left": 999}
    assert answers[-3:] == [{"ok": True, "balance": 997, "left": 997}, {"ok": True, "left": 995}, {"ok": True, "balance": 995}]


@fees.case()
def rates_and_kinds_are_checked(run):
    bad_rates = [-1, 1.5, 50.0, True, None, "5", [5], {}]
    bad_kinds = ["deposit", "Withdraw", " transfer ", "", 5, None, [], {}]
    commands = [fee("withdraw", n) for n in bad_rates] + [fee(k, -1) for k in bad_kinds]
    commands += [fee("withdraw", 0), fee("withdraw", 10**30), fee("withdraw", 1)]
    expected = [refused("bad_amount")] * len(bad_rates) + [refused("unknown_command")] * len(bad_kinds)
    assert run(commands) == expected + [was(0), was(0), was(10**30)]


plenty = standing(
    "bank-has-enough-money",
    "The account `bank` always has enough money: its balance may go below zero without any limit, so nothing that "
    "takes money out of it, or concerns how far it may go, is ever refused with `insufficient`. This holds also for "
    "commands added later.",
)


@plenty.case("withdraw", "transfer")
def the_bank_pays_any_amount(run):
    commands = [on("open"), on("withdraw", "bank", amount=10**30), move(10**30, source="bank", target="ann"), on("balance", "bank")]
    assert run(commands)[1:] == [
        {"ok": True, "balance": -(10**30), "left": None},
        {"ok": True, "left": None},
        {"ok": True, "balance": -2 * 10**30},
    ]


@plenty.case("set_limit")
def no_limit_is_too_low_for_the_bank(run):
    limit = on("set_limit", "bank", limit=3)
    commands = [on("withdraw", "bank", amount=10), limit, on("set_limit", "bank", limit=0), on("withdraw", "bank", amount=10)]
    assert run(commands)[1:] == [was(0), was(3), {"ok": True, "balance": -20, "left": None}]


nothing_taken = "it takes no money out of an account and limits none"
for command in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "audit", "set_fee"):
    plenty.exempt_command(command, nothing_taken)

endless = standing(
    "bank-available-is-null",
    "Wherever an answer says how much can still be taken out of an account (such as `left`), it is `null` for the "
    "account `bank`. This holds also for commands added later.",
)


@endless.case("withdraw", "transfer")
def left_of_the_bank_is_null(run):
    commands = [on("open"), on("deposit", "bank", amount=5), on("withdraw", "bank", amount=1), move(1, source="bank", target="ann")]
    commands += [move(1, source="ann", target="bank")]
    assert run(commands)[2:] == [{"ok": True, "balance": 4, "left": None}, {"ok": True, "left": None}, {"ok": True, "left": 0}]


for command in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "audit", "set_limit", "set_fee"):
    endless.exempt_command(command, "its answer does not say how much can be taken out")

for command in ("accounts", "total"):
    plenty.exempt_command(command, "it takes no money out of an account and limits none")

for command in ("accounts", "total"):
    endless.exempt_command(command, "its answer does not say how much can be taken out")


plenty.exempt_command("close", "it takes no money out of an account and limits none")
endless.exempt_command("close", "its answer does not say how much can be taken out")


@plenty.case("hold", "capture")
def the_bank_holds_any_amount(run):
    commands = [on("hold", "bank", amount=10**30), {"do": "capture", "hold": 1}, on("balance", "bank")]
    assert run(commands) == [{"ok": True, "hold": 1}, {"ok": True, "left": None}, {"ok": True, "balance": -(10**30)}]


for command in ("release", "holds", "available"):
    plenty.exempt_command(command, "it takes no money out of an account and limits none")


@endless.case("available", "capture")
def available_of_the_bank_is_null(run):
    commands = [on("hold", "bank", amount=3), on("available", "bank"), {"do": "capture", "hold": 1}]
    assert run(commands)[1:] == [{"ok": True, "available": None}, {"ok": True, "left": None}]


for command in ("hold", "release", "holds"):
    endless.exempt_command(command, "its answer does not say how much can be taken out")


plenty.exempt_command("undo", "it is never refused with `insufficient`: it only restores an earlier state")
endless.exempt_command("undo", "its answer does not say how much can be taken out")




@plenty.case("batch", "withdraw")
def the_bank_pays_any_amount_in_a_batch(run):
    batch = {"do": "batch", "commands": [on("withdraw", "bank", amount=10**30)]}
    assert run([batch])[-1] == {"ok": True, "results": [{"ok": True, "balance": -(10**30), "left": None}]}


@endless.case("batch", "available")
def available_of_the_bank_is_null_in_a_batch(run):
    batch = {"do": "batch", "commands": [on("available", "bank")]}
    assert run([batch])[-1] == {"ok": True, "results": [{"ok": True, "available": None}]}


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@plenty.case("interest")
def the_bank_pays_any_interest(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 200}]
    commands += [interest(10**30), {"do": "balance", "account": "bank"}]
    assert run(commands)[2:] == [paid(2 * 10**28), {"ok": True, "balance": -2 * 10**28}]


@endless.case("interest")
def left_of_the_bank_is_null_after_interest(run):
    assert run([interest(1)]) == [paid(0)]


@plenty.case("set_daily_limit", "withdraw")
def the_bank_gets_no_daily_limit(run):
    commands = [on("set_daily_limit", "bank", amount=0), on("withdraw", "bank", amount=10**30)]
    assert run(commands) == [refused("reserved"), {"ok": True, "balance": -(10**30), "left": None}]




endless.exempt_command("set_daily_limit", "its answer does not say how much can be taken out")
endless.exempt_command("next_day", "its answer does not say how much can be taken out")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@plenty.case("schedule", "next_day")
def the_bank_pays_any_planned_amount(run):
    commands = [on("open"), plan(10**30, "bank", "ann"), {"do": "next_day"}, on("balance", "bank")]
    assert run(commands)[2:] == [{"ok": True, "day": 2, "failed": []}, {"ok": True, "balance": -(10**30)}]


for command in ("cancel_payment", "payments"):
    plenty.exempt_command(command, "it takes no money out of an account and limits none")
for command in ("schedule", "cancel_payment", "payments"):
    endless.exempt_command(command, "its answer does not say how much can be taken out")


plenty.exempt_command("rename", "it takes no money out of an account and limits none; `bank` cannot be renamed")
endless.exempt_command("rename", "its answer does not say how much can be taken out")


plenty.exempt_command("set_owner", "it takes no money out and concerns no amount")
endless.exempt_command("set_owner", "its answer says nothing about what can be taken out")


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@plenty.case("set_minimum")
def the_bank_is_never_short_of_a_minimum(run):
    assert run([minimum(5, "bank")]) == [{"ok": False, "error": "reserved"}]


endless.exempt_command("set_minimum", "it is refused for `bank` and its answer says nothing about what can be taken out")


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@plenty.case("split")
def the_bank_splits_any_amount(run):
    commands = [on("open"), split(10**30, ("ann", 1), source="bank")]
    assert run(commands)[-1] == {"ok": True, "shares": [10**30], "left": None}


@endless.case("split")
def left_of_the_bank_is_null_after_a_split(run):
    assert run([on("open"), split(1, ("ann", 1), source="bank")])[-1]["left"] is None


@fees.case()
def a_split_costs_one_transfer_fee_of_the_whole_amount(run):
    commands = two_accounts(1000) + [on("open", "cat"), fee("withdraw", 10000), fee("transfer", 100)]
    commands += [split(101, ("bob", 1), ("cat", 1)), on("balance", "bank"), fee("split", 1)]
    assert run(commands)[-3:] == [{"ok": True, "shares": [51, 50], "left": 897}, {"ok": True, "balance": 2}, refused("unknown_command")]


plenty.exempt_command("summary", "it takes no money out of an account and limits none")
endless.exempt_command("summary", "its answer does not say how much can be taken out")
