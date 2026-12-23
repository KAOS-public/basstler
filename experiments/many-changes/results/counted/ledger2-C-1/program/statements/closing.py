from kit import standing, statement

DONE = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(source, target, amount=1):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


CLOSED_ANN = [on("open"), on("close")]

closing = statement(
    "close",
    '`{"do": "close", "account": name}` closes the account and answers `{"ok": true}` with no further fields. Names '
    "are looked up as in `lookups`. The balance must be exactly 0 (above or below is refused with `not_empty`); credit "
    "limit, history and being frozen do not matter, so a frozen account with balance 0 can be closed. An account with "
    "a hold that has not ended is refused with `not_empty` too, and so is one with a minimum above 0 (see `minimum-is-kept`). The account "
    "`bank` can never be closed: it is refused with `reserved`, whatever its balance or state. No command "
    "opens a closed account again; only `undo` of the `close` does (see `undo`). What holds for a closed account is in `closed-account`, "
    "`closed-accounts-not-listed` and `closing-ends-plans`.",
)


@closing.case()
def only_an_empty_account_is_closed(run):
    commands = [on("open"), on("set_limit", limit=5), on("withdraw", amount=5), on("close"), on("deposit", amount=6)]
    commands += [on("close"), on("withdraw", amount=1), on("freeze"), on("close")]
    answers = run(commands)
    assert [answers[3], answers[5], answers[8]] == [refused("not_empty"), refused("not_empty"), DONE]


@closing.case()
def the_bank_is_never_closed(run):
    commands = [on("close", "bank"), on("freeze", "bank"), on("close", "bank"), on("unfreeze", "bank")]
    commands += [on("deposit", "bank", amount=1), on("close", "bank")]
    answers = run(commands)
    assert [answers[0], answers[2], answers[5]] == [refused("reserved")] * 3


closed = standing(
    "closed-account",
    "A closed account still answers `balance` (which is 0) and `history` (its entries from before, also with `first`). "
    "Every other command that names it in any role, also `close` and also every command added later (also one that "
    "only reads), is refused with `closed` (its place is in `error-order`) and changes nothing. Its name stays taken: "
    "`open` with it, and `rename` to it, are refused with `exists`.",
)


@closed.case("balance", "history")
def balance_and_history_are_still_answered(run):
    commands = [on("open"), on("deposit", amount=2), on("withdraw", amount=2), on("close"), on("balance"), on("history", first=1)]
    assert run(commands)[-2:] == [
        {"ok": True, "balance": 0},
        {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 2, "balance": 2, "day": 1}]},
    ]


@closed.case("deposit", "withdraw", "freeze", "unfreeze", "set_limit", "close")
def commands_on_a_closed_account_are_refused(run):
    commands = [on("open"), on("freeze"), on("close"), on("deposit", amount=1), on("withdraw", amount=1), on("freeze")]
    commands += [on("unfreeze"), on("set_limit", limit=1), on("close")]
    assert run(commands)[3:] == [refused("closed")] * 6


@closed.case("transfer")
def a_closed_account_neither_pays_nor_receives(run):
    commands = CLOSED_ANN + [on("open", "bob"), on("deposit", "bob", amount=3), move("ann", "bob"), move("bob", "ann")]
    commands += [on("balance", "bob")]
    assert run(commands)[-3:] == [refused("closed"), refused("closed"), {"ok": True, "balance": 3}]


@closed.case("open")
def the_name_stays_taken(run):
    assert run(CLOSED_ANN + [on("open"), on("open", " ann ")])[2:] == [refused("exists")] * 2


for command in ("set_fee", "audit", "accounts", "total"):
    closed.exempt_command(command, "it names no account")

unlisted = standing(
    "closed-accounts-not-listed",
    "A closed account appears in no list of accounts in any answer, also not in lists added later. `first` counts only "
    "the accounts that are listed. Its entries stay in its own `history`, which is no list of accounts.",
)


@unlisted.case("accounts", "close")
def closed_accounts_are_left_out(run):
    commands = CLOSED_ANN + [on("open", "cat"), {"do": "accounts"}, {"do": "accounts", "first": 2}]
    expected = [{"account": name, "balance": 0} for name in ("bank", "cat")]
    assert run(commands)[-2:] == [{"ok": True, "accounts": expected}] * 2


for command in ("open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "total"):
    unlisted.exempt_command(command, "its answer has no list")
unlisted.exempt_command("history", "its list holds entries of one account, not accounts")
unlisted.exempt_command("audit", "its list holds names of commands, not accounts")

plans = standing(
    "closing-ends-plans",
    "When an account is closed, everything still planned for a later time that has this account on either side (as "
    "the one paying or the one receiving) ends at that moment without having happened: it is never carried out, so it "
    "changes no balance, costs no fee, makes no history entry and uses up no number, also for the other account. A "
    "refused `close` ends nothing. Design: a command that plans something makes `Bank.close` drop it.",
)

for command in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit",
                "set_fee", "audit", "accounts", "total"):
    plans.exempt_command(command, "it plans nothing and ends no plan")


@closed.case("hold", "holds", "available")
def a_closed_account_holds_nothing(run):
    commands = CLOSED_ANN + [on("hold", amount=1), on("holds"), on("available")]
    assert run(commands)[2:] == [refused("closed")] * 3


for command in ("release", "capture"):
    closed.exempt_command(command, "it names no account, and a closed account has no hold that has not ended")

for command in ("hold", "release", "capture", "holds", "available"):
    unlisted.exempt_command(command, "its answer has no list of accounts")
    plans.exempt_command(command, "it plans nothing: a hold never happens by itself")


closed.exempt_command("undo", "it names no account; taking back a `close` makes the account open, see `undo`")
unlisted.exempt_command("undo", "its answer has no list")


@closed.case("batch", "deposit")
def a_batch_cannot_use_a_closed_account(run):
    batch = {"do": "batch", "commands": [on("open", "bob"), on("deposit", amount=1)]}
    assert run(CLOSED_ANN + [batch])[-1] == {"ok": False, "error": "closed", "at": 1}


@unlisted.case("batch", "accounts", "close")
def lists_inside_a_batch_leave_closed_accounts_out(run):
    batch = {"do": "batch", "commands": [on("open"), on("close"), {"do": "accounts"}]}
    assert run([batch])[-1]["results"][-1] == {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}




closed.exempt_command("interest", "it names no account; a closed account has balance 0 and so gets no interest")
unlisted.exempt_command("interest", "its answer has no list")
plans.exempt_command("interest", "it plans nothing: interest is paid at once")


unlisted.exempt_command("set_daily_limit", "its answer has no list")
unlisted.exempt_command("next_day", "its list holds numbers of payments and errors, no accounts")


plans.exempt_command("set_daily_limit", "it plans nothing: a daily limit never happens by itself")


closed.exempt_command("next_day", "it names no account")


@closed.case("set_daily_limit")
def a_closed_account_gets_no_daily_limit(run):
    assert run(CLOSED_ANN + [on("set_daily_limit", amount=1)])[-1] == refused("closed")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@closed.case("schedule")
def nothing_is_planned_for_a_closed_account(run):
    commands = CLOSED_ANN + [on("open", "bob"), plan(1), plan(1, "bob", "ann")]
    assert run(commands)[-2:] == [refused("closed")] * 2


closed.exempt_command("cancel_payment", "it names no account; `close` ends the payments of the account")
closed.exempt_command("payments", "it names no account; `close` ends the payments of the account")


@unlisted.case("payments", "close")
def a_closed_account_is_in_no_listed_payment(run):
    commands = [on("open"), on("open", "bob"), plan(1), plan(1, "bob", "ann"), on("close"), {"do": "payments"}]
    assert run(commands)[-1] == {"ok": True, "payments": []}


for command in ("schedule", "cancel_payment"):
    unlisted.exempt_command(command, "its answer has no list")


@plans.case("close", "schedule", "payments", "next_day", "cancel_payment", "batch", "undo")
def closing_ends_the_payments_of_both_sides(run):
    commands = [on("open"), on("open", "bob"), on("open", "cat"), on("deposit", "bob", amount=9)]
    commands += [plan(1), plan(2, "bob", "ann"), plan(3, "bob", "cat"), {"do": "batch", "commands": [on("close")]}]
    commands += [{"do": "payments"}, cancel(1), {"do": "next_day"}, on("history", "bob")]
    answers = run(commands + [{"do": "undo"}, {"do": "undo"}, {"do": "payments"}])
    assert [each["payment"] for each in answers[8]["payments"]] == [3]
    assert answers[9:11] == [refused("unknown_payment"), {"ok": True, "day": 2, "failed": []}]
    assert [(entry["number"], entry["amount"]) for entry in answers[11]["entries"]] == [(1, 9), (2, -3)]
    assert [each["payment"] for each in answers[-1]["payments"]] == [3, 2, 1]


@plans.case("close", "payments")
def a_refused_closing_ends_nothing(run):
    commands = [on("open"), on("open", "bob"), on("deposit", amount=1), plan(1), on("close"), {"do": "payments"}]
    assert len(run(commands)[-1]["payments"]) == 1


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


unlisted.exempt_command("rename", "its answer has no list")


@closed.case("rename")
def a_closed_account_is_not_renamed_and_its_name_is_not_given(run):
    commands = CLOSED_ANN + [on("open", "bob"), rename(), rename("ann", "bob")]
    assert run(commands)[3:] == [refused("closed"), refused("exists")]


@plans.case("rename", "close", "schedule", "payments")
def closing_after_renaming_ends_the_payments(run):
    commands = [on("open"), on("open", "bob"), plan(1), plan(1, "bob", "ann"), rename(), on("open"), plan(2)]
    commands += [on("close", "anna"), {"do": "payments"}]
    assert run(commands)[-1]["payments"] == [{"payment": 3, "from": "ann", "to": "bob", "amount": 2, "day": 2}]


@closed.case("set_owner")
def a_closed_account_gets_no_owner(run):
    assert run(CLOSED_ANN + [on("set_owner", owner="Bo")])[-1] == refused("closed")


unlisted.exempt_command("set_owner", "its answer has no list")
plans.exempt_command("set_owner", "it plans nothing: an owner never does anything by itself")


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@closed.case("set_minimum")
def a_closed_account_gets_no_minimum(run):
    assert run(CLOSED_ANN + [minimum(0)])[-1] == refused("closed")


unlisted.exempt_command("set_minimum", "its answer has no list")


plans.exempt_command("set_minimum", "it plans nothing: a minimum never does anything by itself")


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@closed.case("split")
def a_closed_account_neither_splits_nor_gets_a_share(run):
    commands = CLOSED_ANN + [on("open", "bob"), on("open", "cat"), on("deposit", "bob", amount=3)]
    commands += [split(1, ("cat", 1)), split(2, ("cat", 1), ("ann", 1), source="bob"), on("balance", "cat")]
    assert run(commands)[-3:] == [refused("closed"), refused("closed"), {"ok": True, "balance": 0}]


unlisted.exempt_command("split", "its answer has no list of accounts: `shares` are amounts")
plans.exempt_command("split", "it plans nothing: the shares are paid at once")


closed.exempt_command("summary", "it names no account; closed ones are left out of its list, see `closed-accounts-not-listed`")
plans.exempt_command("summary", "it plans nothing and ends no plan")


@unlisted.case("summary", "close")
def closed_accounts_are_left_out_of_the_summary(run):
    commands = CLOSED_ANN + [on("open", "cat"), {"do": "summary", "day": 1}, {"do": "summary", "day": 1, "first": 2}]
    expected = [{"account": name, "start": 0, "in": 0, "out": 0, "fees": 0, "end": 0} for name in ("bank", "cat")]
    assert run(commands)[-2:] == [{"ok": True, "accounts": expected}] * 2
