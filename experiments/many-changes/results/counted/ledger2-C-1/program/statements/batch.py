from kit import standing, statement

DONE = {"ok": True}
UNDO = {"do": "undo"}
AUDIT = {"do": "audit"}


def refused(code, **more):
    return {"ok": False, "error": code, **more}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def batch(*commands, **more):
    return {"do": "batch", "commands": list(commands), **more}


def done(*results):
    return {"ok": True, "results": list(results)}


RICH = [on("open"), on("open", "bob"), on("deposit", amount=100)]

batching = statement(
    "batch",
    '`{"do": "batch", "commands": [command, ...]}` runs the commands, each an object as it would stand on a line of its '
    "own, in order, each seeing what those before it did. It answers with `results`, the list of their answers in that "
    'order (each whole, with `"ok": true`), and no other fields. The list may be empty. Each command does exactly what '
    "it would do alone: the same checks, fees, history entries (with its own `kind`, not `batch`) and numbers. Commands "
    "that only read may be in it; an `audit` inside a batch does not yet list this batch or anything in it. `first` "
    "works inside for the commands that have it and is ignored on the `batch` itself. A batch is one command: `audit` "
    "lists it once as `batch`, not its commands, also when it is empty or only reads, and one `undo` takes all of it "
    "back.",
)


@batching.case()
def runs_in_order_and_answers_each(run):
    commands = [batch(on("open"), on("deposit", amount=5), on("balance"), on("history", first=1), first=0), AUDIT]
    assert run(commands) == [
        done(DONE, {"ok": True, "balance": 5}, {"ok": True, "balance": 5},
             {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 5, "balance": 5, "day": 1}]}),
        {"ok": True, "commands": ["batch"]},
    ]


@batching.case()
def one_undo_takes_all_of_it_back(run):
    commands = [on("open"), batch(on("deposit", amount=1), AUDIT, on("deposit", amount=2)), AUDIT, UNDO, on("balance"), AUDIT]
    answers = run(commands)
    assert answers[1]["results"][1] == {"ok": True, "commands": ["open"]}
    assert answers[2:] == [
        {"ok": True, "commands": ["open", "batch"]},
        DONE,
        {"ok": True, "balance": 0},
        {"ok": True, "commands": ["open"]},
    ]


@batching.case()
def empty_and_reading_batches_are_listed_and_undone(run):
    commands = [batch(), batch({"do": "total"}), AUDIT, UNDO, UNDO, AUDIT, UNDO]
    assert run(commands) == [
        done(),
        done({"ok": True, "total": 0}),
        {"ok": True, "commands": ["batch", "batch"]},
        DONE,
        DONE,
        {"ok": True, "commands": []},
        refused("nothing_to_undo"),
    ]


whole = statement(
    "batch-all-or-nothing",
    "When a command of a `batch` is refused, the commands after it are not run and the whole batch is refused and "
    'changes nothing: no balance, account, hold, setting or history entry, and no number is used up. The answer is '
    '`{"ok": false, "error": code, "at": position}`: the code that command got, seeing what those before it did, and '
    "its position in `commands`, starting at 0. The refused batch is not listed by `audit` and `undo` passes over it.",
)


@whole.case()
def the_first_refused_command_refuses_all(run):
    commands = RICH + [batch(on("withdraw", amount=60), on("withdraw", amount=60), {"do": "shut"}), on("balance"), AUDIT]
    commands += [batch({"do": "shut"}), UNDO, on("balance")]
    assert run(commands)[3:] == [
        refused("insufficient", at=1),
        {"ok": True, "balance": 100},
        {"ok": True, "commands": ["open", "open", "deposit"]},
        refused("unknown_command", at=0),
        DONE,
        {"ok": True, "balance": 0},
    ]


@whole.case()
def no_number_is_used_up(run):
    pay = on("deposit", amount=1)
    commands = [on("open"), batch(pay, on("hold", amount=1), on("open")), batch(pay, on("hold", amount=1)), on("history")]
    answers = run(commands)
    assert answers[1] == refused("exists", at=2)
    assert answers[2]["results"][1] == {"ok": True, "hold": 1}
    assert [entry["number"] for entry in answers[3]["entries"]] == [1]


nested = statement(
    "batch-bad-command",
    "A `batch` with a command whose `do` is `batch` or `undo` anywhere in it is refused as a whole with `bad_command`, "
    "without `at`, before any of its commands is run or checked (its place is in `error-order`). Nothing changes.",
)


@nested.case()
def batch_and_undo_cannot_be_inside(run):
    commands = [on("open"), batch(UNDO), batch(batch()), batch({"do": "shut"}, on("open", ""), UNDO), AUDIT]
    assert run(commands)[1:] == [refused("bad_command")] * 3 + [{"ok": True, "commands": ["open"]}]
    assert run([batch(UNDO)]) == [refused("bad_command")]


every = standing(
    "batch-takes-every-command",
    "Every command except `batch` and `undo`, also every command added later, can stand in a `batch`, where it answers "
    "and acts as it would alone, and is taken back with the batch when a later command of it is refused.",
)

# a start with something of every kind, and questions whose answers show the state and the next numbers
SETUP = RICH + [on("set_limit", limit=5), on("hold", amount=10), on("hold", amount=20), on("open", "cat")]
PROBES = [{"do": "accounts"}, {"do": "total"}, on("hold", amount=1), on("set_limit", limit=0)]
PROBES += [{"do": "set_fee", "kind": kind, "rate": 0} for kind in ("withdraw", "transfer")]
PROBES += [on(do, name) for name in ("ann", "bob", "cat") for do in ("balance", "history", "holds", "available")]
PROBES += [on("deposit", amount=1), on("history")]


def same_inside_as_alone(run, command, before=()):
    start = SETUP + list(before)
    alone = run(start + [command])[-1]
    assert alone["ok"], alone
    assert run(start + [batch(command)])[-1] == done(alone)
    rolled_back = run(start + [batch(command, {"do": "shut"})] + PROBES)[len(start):]
    assert rolled_back == [refused("unknown_command", at=1)] + run(start + PROBES)[len(start):]


@every.case("open", "deposit", "withdraw", "transfer", "close", "batch")
def money_and_account_commands(run):
    for command in (on("open", "dan"), on("deposit", amount=7), on("withdraw", amount=3), move(3), on("close", "cat")):
        same_inside_as_alone(run, command)


@every.case("freeze", "unfreeze", "set_limit", "set_fee", "batch")
def setting_commands(run):
    same_inside_as_alone(run, on("freeze"))
    same_inside_as_alone(run, on("unfreeze"), before=[on("freeze")])
    same_inside_as_alone(run, on("set_limit", limit=50))
    same_inside_as_alone(run, {"do": "set_fee", "kind": "withdraw", "rate": 500})


@every.case("hold", "release", "capture", "batch")
def hold_commands(run):
    for command in (on("hold", amount=3), {"do": "release", "hold": 1}, {"do": "capture", "hold": 2}):
        same_inside_as_alone(run, command)


@every.case("balance", "history", "holds", "available", "audit", "accounts", "total", "batch")
def reading_commands(run):
    for do in ("balance", "history", "holds", "available", "audit", "accounts", "total"):
        same_inside_as_alone(run, on(do))


every.exempt_command("undo", "it cannot be in a batch, see `batch-bad-command`")


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@every.case("interest", "batch")
def interest_in_a_batch(run):
    same_inside_as_alone(run, interest(1000))


@every.case("set_daily_limit", "next_day", "batch")
def day_commands(run):
    same_inside_as_alone(run, {"do": "next_day"})
    same_inside_as_alone(run, on("set_daily_limit", amount=5))
    daily = on("set_daily_limit", amount=0)
    answers = run([on("open"), batch(daily, {"do": "next_day"}, {"do": "shut"}), daily, {"do": "next_day"}])
    assert answers[-2:] == [{"ok": True, "before": None}, {"ok": True, "day": 2, "failed": []}]


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@every.case("schedule", "cancel_payment", "payments", "next_day", "batch")
def payment_commands(run):
    before = [plan(5), plan(1000)]
    for command in (plan(1, day=3), cancel(1), {"do": "payments"}, {"do": "next_day"}):
        same_inside_as_alone(run, command, before)
    start = SETUP + before
    probes = [{"do": "payments"}, plan(1, day=9), on("history")]
    failing = batch(plan(1), cancel(1), {"do": "next_day"}, {"do": "shut"})
    assert run(start + [failing] + probes)[len(start) + 1 :] == run(start + probes)[len(start) :]


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@every.case("rename", "batch")
def renaming_in_a_batch(run):
    same_inside_as_alone(run, rename(), before=[on("freeze")])
    commands = [on("open"), batch(rename(), on("deposit", "anna", amount=2), on("open"), on("balance"))]
    assert run(commands)[-1] == done(DONE, {"ok": True, "balance": 2}, DONE, {"ok": True, "balance": 0})


@every.case("set_owner", "batch")
def an_owner_given_in_a_refused_batch_is_taken_back(run):
    opening = {"do": "open", "account": "ann"}
    owner = {"do": "set_owner", "account": "ann", "owner": "Bo"}
    batch = {"do": "batch", "commands": [owner, opening]}
    assert run([opening, batch, owner])[1:] == [{"ok": False, "error": "exists", "at": 1}, {"ok": True, "before": None}]


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@every.case("set_minimum")
def a_minimum_in_a_batch(run):
    same_inside_as_alone(run, minimum(20), before=[on("open"), on("deposit", amount=50)])


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@every.case("batch", "split")
def a_split_works_in_a_batch_and_goes_back_with_it(run):
    commands = [on("open"), on("open", "bob"), on("deposit", amount=10)]
    commands += [{"do": "batch", "commands": [split(4, ("bob", 1)), split(7, ("bob", 1))]}, on("balance", "bob")]
    commands += [{"do": "batch", "commands": [split(4, ("bob", 1))]}]
    assert run(commands)[3:] == [
        {"ok": False, "error": "insufficient", "at": 1},
        {"ok": True, "balance": 0},
        {"ok": True, "results": [{"ok": True, "shares": [4], "left": 6}]},
    ]


@every.case("summary", "batch")
def a_summary_in_a_batch(run):
    same_inside_as_alone(run, {"do": "summary", "day": 1})
