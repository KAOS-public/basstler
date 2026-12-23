from kit import standing, statement


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(amount):
    return {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}


AUDIT = {"do": "audit"}


def listed(*names):
    return {"ok": True, "commands": list(names)}


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


shown = statement(
    "audit",
    '`{"do": "audit"}` answers with `commands`, the list of the names (`do`) of the accepted commands so far that '
    "`audit-lists-changing-commands` counts, oldest first, one for each time such a command was accepted, over all "
    "accounts together. When there are none yet the list is empty. It needs no account and only reads.",
)


@shown.case()
def lists_names_oldest_first_and_repeats_them(run):
    pay = on("deposit", amount=1)
    commands = [AUDIT, on("open"), pay, on("open", "bob"), pay, AUDIT, AUDIT]
    answers = run(commands)
    assert answers[0] == listed()
    assert answers[-2:] == [listed("open", "deposit", "open", "deposit")] * 2


audited = standing(
    "audit-lists-changing-commands",
    "Every accepted command is listed by `audit` under its name (`do`), except a command that only reads "
    "(`balance`, `history`, `audit`, and every command added later that only reads), and `undo`. A command that `undo` "
    "has taken back is no longer listed (see `undo`). Every other command that does not only "
    "read is listed also when it happens to leave everything as it was, such as freezing a frozen account or setting "
    "the limit it already has. It is listed once, however many accounts it concerns. A refused command is not listed.",
)


@audited.case("open", "deposit", "withdraw", "transfer")
def money_commands_are_listed_once_each(run):
    commands = [on("open"), on("open", "bob"), on("deposit", amount=5), on("withdraw", amount=1), move(2), AUDIT]
    assert run(commands)[-1] == listed("open", "open", "deposit", "withdraw", "transfer")


@audited.case("freeze", "unfreeze", "set_limit")
def commands_that_change_no_balance_are_listed_even_without_effect(run):
    limit = on("set_limit", limit=0)
    commands = [on("open"), on("unfreeze"), on("freeze"), on("freeze"), limit, limit, AUDIT]
    assert run(commands)[-1] == listed("open", "unfreeze", "freeze", "freeze", "set_limit", "set_limit")


@audited.case("balance", "history", "audit")
def commands_that_only_read_are_left_out(run):
    commands = [on("open"), on("balance"), on("history"), AUDIT, AUDIT]
    assert run(commands)[-1] == listed("open")


@audited.case("open", "deposit", "withdraw", "transfer", "freeze", "unfreeze", "set_limit")
def refused_commands_are_not_listed(run):
    commands = [on("open"), on("open", "bob"), on("open"), on("deposit", amount=0), on("withdraw", amount=1), move(1)]
    commands += [on("freeze", "cat"), on("unfreeze", "cat"), on("set_limit", limit=-1), {"do": "shut"}, AUDIT]
    assert run(commands)[-1] == listed("open", "open")


@audited.case("set_fee", "withdraw")
def fees_are_listed_once_with_their_command(run):
    commands = [on("open"), on("deposit", amount=9), fee("withdraw", 0), fee("withdraw", 100), fee("open", 1)]
    commands += [on("withdraw", amount=1), {"do": "audit"}]
    assert run(commands)[-1] == {"ok": True, "commands": ["open", "deposit", "set_fee", "set_fee", "withdraw"]}

@audited.case("accounts", "total")
def account_lists_and_totals_are_left_out(run):
    assert run([on("open"), {"do": "accounts"}, {"do": "total"}, AUDIT])[-1] == listed("open")


@audited.case("close")
def closing_is_listed_only_when_accepted(run):
    commands = [on("open"), on("close", "bank"), on("close"), on("close"), AUDIT]
    assert run(commands)[-1] == listed("open", "close")


@audited.case("hold", "release", "capture", "holds", "available")
def hold_commands_are_listed_unless_they_read_or_are_refused(run):
    commands = [on("open"), on("deposit", amount=5), on("hold", amount=1), on("hold", amount=1), on("hold", amount=9)]
    commands += [{"do": "release", "hold": 1}, {"do": "release", "hold": 1}, {"do": "capture", "hold": 2}]
    commands += [{"do": "capture", "hold": 2}, on("holds"), on("available"), AUDIT]
    assert run(commands)[-1] == listed("open", "deposit", "hold", "hold", "release", "capture")


@audited.case("undo")
def undo_is_not_listed_and_removes_what_it_takes_back(run):
    commands = [on("open"), on("freeze"), {"do": "undo"}, AUDIT]
    assert run(commands)[-1] == listed("open")


@audited.case("batch")
def a_batch_is_listed_once_and_only_when_accepted(run):
    accepted = {"do": "batch", "commands": [on("open"), on("freeze")]}
    refused = {"do": "batch", "commands": [on("open", "bob"), on("open")]}
    assert run([accepted, refused, AUDIT])[-1] == listed("batch")


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@audited.case("interest")
def interest_is_listed_once_also_when_it_pays_nothing(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 200}] + [interest(100), interest(1), interest(0), AUDIT]
    assert run(commands)[-1] == listed("open", "deposit", "interest", "interest")


@audited.case("set_daily_limit", "next_day")
def daily_limits_and_days_are_listed_only_when_accepted(run):
    daily = {"do": "set_daily_limit", "account": "ann", "amount": None}
    commands = [{"do": "open", "account": "ann"}, daily, daily, {**daily, "amount": -1}, {"do": "next_day"}, AUDIT]
    assert run(commands)[-1] == listed("open", "set_daily_limit", "set_daily_limit", "next_day")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@audited.case("schedule", "cancel_payment", "payments")
def payment_commands_are_listed_unless_they_read_or_are_refused(run):
    commands = [on("open"), on("open", "bob"), plan(1), plan(1, day=1), {"do": "payments"}, cancel(1), cancel(1), AUDIT]
    assert run(commands)[-1] == listed("open", "open", "schedule", "cancel_payment")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@audited.case("rename")
def renaming_is_listed_only_when_accepted(run):
    commands = [on("open"), rename("ann"), rename(), rename(), AUDIT]
    assert run(commands)[-1] == listed("open", "rename")


@audited.case("set_owner")
def a_change_of_owner_is_listed(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "set_owner", "account": "ann", "owner": "Bo"}, {"do": "audit"}]
    assert run(commands)[-1] == {"ok": True, "commands": ["open", "set_owner"]}


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@audited.case("set_minimum")
def a_minimum_is_listed_only_when_accepted(run):
    commands = [{"do": "open", "account": "ann"}, minimum(1), minimum(0), {"do": "audit"}]
    assert run(commands)[-1]["commands"] == ["open", "set_minimum"]


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@audited.case("split")
def a_split_is_listed_once(run):
    commands = [on("open"), on("open", "bob"), on("open", "cat"), on("deposit", amount=5)]
    commands += [split(2, ("bob", 1), ("cat", 1)), split(9, ("bob", 1)), AUDIT]
    assert run(commands)[-1] == listed("open", "open", "open", "deposit", "split")


@audited.case("summary")
def a_summary_is_not_listed(run):
    assert run([{"do": "summary", "day": 1}, {"do": "audit"}])[-1] == {"ok": True, "commands": []}
