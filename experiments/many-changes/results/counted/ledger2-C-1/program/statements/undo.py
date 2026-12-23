from kit import standing, statement

DONE = {"ok": True}
UNDO = {"do": "undo"}
NOTHING = {"ok": False, "error": "nothing_to_undo"}
AUDIT = {"do": "audit"}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(amount):
    return {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


def release(number):
    return {"do": "release", "hold": number}


def capture(number):
    return {"do": "capture", "hold": number}


# a start with something of every kind, and commands whose answers show all of the state and the next numbers
SETUP = [on("open"), on("open", "bob"), on("deposit", amount=1000), on("set_limit", limit=5), fee("withdraw", 100)]
SETUP += [fee("transfer", 200), on("hold", amount=10), on("hold", amount=20)]
PROBES = [{"do": "accounts"}, {"do": "total"}, AUDIT]
for name in ("ann", "bob", "cat", "bank"):
    PROBES += [on(do, name) for do in ("balance", "history", "holds", "available")]
PROBES += [on("open", "cat"), on("hold", amount=1), on("set_limit", limit=0), fee("withdraw", 0), fee("transfer", 0)]
PROBES += [on("deposit", "bob", amount=1), on("history", "bob"), move(100), on("withdraw", amount=100), on("history")]


def leaves_no_trace(run, command, before=()):
    """Show that an accepted command followed by `undo` is as if it had never been given."""
    start = SETUP + list(before)
    answers = run(start + [command, UNDO] + PROBES)
    assert answers[len(start)]["ok"], answers[len(start)]
    assert answers[len(start) + 1] == DONE
    assert answers[len(start) + 2 :] == run(start + PROBES)[len(start) :]


undo = statement(
    "undo",
    '`{"do": "undo"}` takes back the last accepted command that does not only read and has not been taken back yet, and '
    'answers `{"ok": true}` with no further fields. Afterwards everything is exactly as if that command had never been '
    "given: balances, accounts, history, holds, frozen and closed state, limits, fees, plans, every list and answer, "
    "and the numbers given out next. So `undo` can be repeated to go back to the very start, where the account `bank` "
    "still exists. `undo` itself never appears in `audit` and cannot be undone: a second `undo` goes further back, it "
    "does not redo. Commands that only read and refused commands are passed over. When there is nothing left to take "
    "back, `undo` is refused with `nothing_to_undo` (its place is in `error-order`). Other fields are ignored.",
)


@undo.case()
def goes_back_to_the_very_start_and_never_redoes(run):
    commands = [UNDO, on("open"), on("deposit", amount=3), UNDO, on("balance"), UNDO, on("balance"), UNDO, AUDIT]
    commands += [on("balance", "bank")]
    assert run(commands) == [
        NOTHING,
        DONE,
        {"ok": True, "balance": 3},
        DONE,
        {"ok": True, "balance": 0},
        DONE,
        {"ok": False, "error": "unknown_account"},
        NOTHING,
        {"ok": True, "commands": []},
        {"ok": True, "balance": 0},
    ]


@undo.case()
def reads_and_refused_commands_are_passed_over(run):
    commands = [on("open"), on("deposit", amount=3), on("withdraw", amount=4), on("balance"), AUDIT, UNDO, on("balance"), AUDIT]
    assert run(commands)[-3:] == [DONE, {"ok": True, "balance": 0}, {"ok": True, "commands": ["open"]}]


@undo.case()
def new_commands_after_an_undo_can_be_undone(run):
    commands = [on("open"), on("deposit", amount=1), UNDO, on("deposit", amount=2), on("deposit", amount=4), UNDO]
    commands += [on("history"), UNDO, UNDO, UNDO]
    answers = run(commands)
    assert answers[-4] == {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 2, "balance": 2, "day": 1}]}
    assert answers[-3:] == [DONE, DONE, NOTHING]


taken_back = standing(
    "undo-takes-back-every-command",
    "Every accepted command that does not only read, also every command added later, can be taken back by `undo`, "
    "and then nothing at all is left of it (see `undo`). Commands that only read are never what `undo` takes back.",
)


@taken_back.case("open", "undo")
def an_opening_is_taken_back(run):
    leaves_no_trace(run, on("open", "cat"))


@taken_back.case("deposit", "withdraw", "transfer")
def money_and_fees_go_back(run):
    for command in (on("deposit", amount=7), on("withdraw", amount=100), move(100)):
        leaves_no_trace(run, command)


@taken_back.case("freeze", "unfreeze")
def freezing_is_taken_back(run):
    leaves_no_trace(run, on("freeze"))
    leaves_no_trace(run, on("freeze"), before=[on("freeze")])
    leaves_no_trace(run, on("unfreeze"), before=[on("freeze")])


@taken_back.case("set_limit", "set_fee")
def settings_go_back(run):
    for command in (on("set_limit", limit=50), fee("withdraw", 5000), fee("transfer", 5000)):
        leaves_no_trace(run, command)


@taken_back.case("close")
def a_closed_account_is_open_again(run):
    leaves_no_trace(run, on("close", "bob"))


@taken_back.case("hold", "release", "capture")
def holds_and_their_numbers_go_back(run):
    for command in (on("hold", amount=3), release(1), capture(2)):
        leaves_no_trace(run, command)


@taken_back.case("balance", "history", "audit", "accounts", "total", "holds", "available")
def reading_commands_are_not_what_is_taken_back(run):
    reading = [on(do) for do in ("balance", "history", "holds", "available")]
    reading += [{"do": do} for do in ("audit", "accounts", "total")]
    assert run([on("open")] + reading + [UNDO] + reading[:1] + [UNDO])[-3:] == [
        DONE,
        {"ok": False, "error": "unknown_account"},
        NOTHING,
    ]


replay = statement(
    "design-undo-replays",
    "Design: `Bank.accepted` keeps the requests of the accepted commands that do not only read or undo, and `Bank.undo` "
    "gives all of them but the last to `Bank._replay`, which calls `Bank._start` and answers them again. A refused `batch` is "
    "rolled back in the same way, by replaying all of `Bank.accepted`. So a new command needs nothing for either, as long "
    "as all state is set in `Bank._start` and what a command does depends only on that state and its request (not on "
    "chance, the clock or anything outside the program).",
)


@replay.case()
def the_state_is_set_only_in_start(run):
    import ast
    from pathlib import Path

    tree = ast.parse((Path(__file__).resolve().parents[1] / "bank.py").read_text(encoding="utf-8"))
    bank = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Bank")
    init = next(node for node in bank.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    assert [ast.unparse(line) for line in init.body] == ["self._start()"]


@taken_back.case("batch")
def a_whole_batch_is_taken_back(run):
    commands = [on("open", "cat"), on("deposit", amount=7), move(100), on("close", "cat"), capture(1)]
    leaves_no_trace(run, {"do": "batch", "commands": commands})


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@taken_back.case("interest")
def interest_is_taken_back(run):
    leaves_no_trace(run, interest(1000))


@taken_back.case("set_daily_limit", "next_day")
def days_and_daily_limits_go_back(run):
    start = [on("open"), on("deposit", amount=50), on("set_daily_limit", amount=20), on("withdraw", amount=20)]
    probes = [on("withdraw", amount=1), on("set_daily_limit", amount=20), {"do": "next_day"}, on("history"), AUDIT]
    for command in (on("set_daily_limit", amount=30), on("set_daily_limit", amount=None), {"do": "next_day"}):
        assert run(start + [command, UNDO] + probes)[len(start) + 2 :] == run(start + probes)[len(start) :]


@taken_back.case("schedule", "cancel_payment", "next_day", "payments")
def payments_their_numbers_and_their_runs_go_back(run):
    def plan(amount, day=2):
        return {"do": "schedule", "from": "ann", "to": "bob", "amount": amount, "day": day}

    start = [on("open"), on("open", "bob"), on("deposit", amount=50), plan(5), plan(500), plan(1, day=3)]
    probes = [{"do": "payments"}, plan(1, day=9), {"do": "next_day"}, on("history"), AUDIT]
    for command in (plan(7), {"do": "cancel_payment", "payment": 1}, {"do": "next_day"}):
        answers = run(start + [command, {"do": "payments"}, UNDO] + probes)
        assert answers[len(start) + 3 :] == run(start + probes)[len(start) :]


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@taken_back.case("rename")
def a_renaming_is_taken_back(run):
    plans = [{"do": "schedule", "from": source, "to": target, "amount": 1, "day": 2} for source, target in (("ann", "bob"), ("bob", "ann"))]
    leaves_no_trace(run, rename("cat"), before=plans + [on("freeze"), on("set_daily_limit", amount=50)])


@taken_back.case("set_owner")
def a_change_of_owner_is_taken_back(run):
    def own(owner, **more):
        return on("set_owner", owner=owner, **more)

    leaves_no_trace(run, own("Bo"))
    commands = [on("open"), own("Bo"), own(None, by="Bo"), UNDO, own("Cy"), own("Cy", by="Bo")]
    assert run(commands)[-2:] == [{"ok": False, "error": "not_allowed"}, {"ok": True, "before": "Bo"}]


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@taken_back.case("set_minimum")
def a_minimum_is_taken_back(run):
    leaves_no_trace(run, minimum(40))


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@taken_back.case("split")
def a_split_and_its_fee_are_taken_back(run):
    leaves_no_trace(run, split(100, ("bob", 2), ("bank", 1)))


@taken_back.case("summary", "undo")
def a_summary_is_not_what_is_taken_back(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "summary", "day": 1}, {"do": "undo"}, {"do": "audit"}]
    assert run(commands)[-2:] == [{"ok": True}, {"ok": True, "commands": []}]
