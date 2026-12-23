from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
NEXT_DAY = {"do": "next_day"}


def summary(day):
    return {"do": "summary", "day": day}


def row(account, start, came, out, fees, end):
    return {"account": account, "start": start, "in": came, "out": out, "fees": fees, "end": end}


summing = statement(
    "summary",
    "`summary` only reads. It answers `accounts`, a list with one item for each account that is not closed now (see "
    "`closed_not_listed`, `account_order`, `first_entries`), each with exactly the fields `account`, `start`, `in`, "
    "`out`, `fees` and `end`, about the day `day` (see `days`). `start` is the balance before the first entry of that "
    "day and `end` the balance after its last; on a day without entries both are the balance the account had then. `in` "
    "is all money that came in on that day, also the fees that `bank` receives; `out` all money that left except fees; "
    "`fees` the fees the account paid. All three are at least 0. An account opened after that day is listed too, with 0 "
    "everywhere. `day` must be a JSON whole number (not `true`, `1.0` or text) from 1 to today, both included, "
    "otherwise the command is refused with `bad_day`.",
)


@summing.case()
def a_day_with_money_in_out_and_fees(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 250}
    got = run([OPEN, {**DEPOSIT, "amount": 100}, fee, NEXT_DAY, {**DEPOSIT, "amount": 50},
               {**WITHDRAW, "amount": 30}, NEXT_DAY, DEPOSIT, summary(2)])
    assert got[-1] == {"ok": True, "accounts": [row("bank", 0, 1, 0, 0, 1), row("ann", 100, 50, 30, 1, 119)]}


@summing.case()
def days_without_entries_and_accounts_opened_later(run):
    got = run([OPEN, DEPOSIT, NEXT_DAY, NEXT_DAY, BOB, {**DEPOSIT, "account": "bob"}, summary(2), summary(1)])
    bank = row("bank", 0, 0, 0, 0, 0)
    assert got[-2]["accounts"] == [bank, row("ann", 500, 0, 0, 0, 500), row("bob", 0, 0, 0, 0, 0)]
    assert got[-1]["accounts"] == [bank, row("ann", 0, 500, 0, 0, 500), row("bob", 0, 0, 0, 0, 0)]


@summing.case()
def a_day_before_the_first_or_after_today_is_refused(run):
    bad = [0, -1, 3, 1.0, 1.5, True, "1", None, [1]]
    got = run([NEXT_DAY, *(summary(day) for day in bad), summary(1), summary(2)])
    assert got[1:-2] == [{"ok": False, "error": "bad_day"}] * len(bad)
    assert got[-2]["ok"] and got[-1]["ok"]


adding = standing(
    "summary_adds_up",
    "Every entry, whatever command wrote it, also one added later, counts in the `summary` of its day in exactly one of "
    "`in` (money coming in), `fees` (money leaving in an entry of the kind `fee`) and `out` (all other money leaving), "
    "so that `start` + `in` - `out` - `fees` = `end`.",
)


def figures(run, *commands, day=1):
    """`in`, `out` and `fees` of ann and bob after the commands, each account adding up."""
    got = run([OPEN, BOB, *commands, summary(day)])[-1]["accounts"]
    assert all(a["start"] + a["in"] - a["out"] - a["fees"] == a["end"] for a in got)
    return [(a["in"], a["out"], a["fees"]) for a in got[1:]]


def fee_of(kind):
    return {"do": "set_fee", "kind": kind, "rate": 1000}


@adding.case("deposit", "withdraw", "set_fee", "summary")
def deposits_and_withdrawals_count(run):
    assert figures(run, fee_of("withdraw"), DEPOSIT, WITHDRAW) == [(500, 200, 20), (0, 0, 0)]


@adding.case("transfer", "split")
def money_moved_is_out_for_one_and_in_for_the_other(run):
    share = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}
    for command in [MOVE, share]:
        assert figures(run, fee_of("transfer"), DEPOSIT, command) == [(500, 100, 10), (100, 0, 0)]


@adding.case("capture", "hold", "release")
def captured_money_is_out_and_held_money_is_not(run):
    hold = {"do": "hold", "account": "ann", "amount": 100}
    assert figures(run, DEPOSIT, hold, {"do": "capture", "hold": 1}) == [(500, 100, 0), (0, 0, 0)]
    assert figures(run, DEPOSIT, hold, {"do": "release", "hold": 1}) == [(500, 0, 0), (0, 0, 0)]


@adding.case("interest")
def interest_is_in(run):
    assert figures(run, DEPOSIT, {"do": "interest", "rate": 1000}) == [(550, 0, 0), (0, 0, 0)]


@adding.case("next_day", "schedule")
def a_planned_payment_counts_on_the_day_it_runs(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}
    commands = [fee_of("transfer"), DEPOSIT, plan, NEXT_DAY]
    assert figures(run, *commands, day=2) == [(0, 100, 10), (100, 0, 0)]
    assert figures(run, *commands) == [(500, 0, 0), (0, 0, 0)]


@adding.case("batch", "undo")
def a_batch_counts_and_what_is_undone_does_not(run):
    batch = {"do": "batch", "commands": [DEPOSIT, MOVE]}
    assert figures(run, batch) == [(500, 100, 0), (100, 0, 0)]
    assert figures(run, batch, {"do": "undo"}) == [(0, 0, 0), (0, 0, 0)]


for do in ["open", "rename", "close"]:
    adding.exempt_command(do, "it writes no entry")
for do in ["balance", "history", "holds", "available", "accounts", "total", "audit", "payments"]:
    adding.exempt_command(do, "it only reads")
for do in ["freeze", "unfreeze", "set_limit", "set_daily_limit", "set_minimum", "set_owner", "cancel_payment"]:
    adding.exempt_command(do, "it writes no entry")
